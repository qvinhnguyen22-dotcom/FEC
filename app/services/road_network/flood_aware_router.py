# -*- coding: utf-8 -*-
"""Flood-Aware Road Graph & Per-Vehicle Dijkstra Shortest-Path Engine.

Operates directly on persisted `RoadSegment` rows (real multi-vertex OSM streets or
user-uploaded Data Center road graphs) using the EXACT SAME predicted flood depth per
segment that colors the Tactical Map — guaranteeing 100% mathematical & visual agreement:
  - Dry roads (< 10 cm): shortest/fastest path.
  - Flooded roads exceeding a vehicle's `max_wading_depth_cm`: penalized as an
    impassable wall (500M VND), forcing real geographic detour onto parallel dry/shallow
    elevated streets & bridges on the same graph!
  - Returns exact street distance, flood-adjusted travel time, true max depth traversed,
    multi-vertex [[lat, lng], ...] polyline, and real OSM street names.
"""

from dataclasses import dataclass, field
import heapq
import json
import math
from typing import Any, Dict, List, Optional, Set, Tuple

from app.models.schema import RoadSegment
from app.services.economic_engine.formulas import calculate_p_stall
from app.services.flood_intelligence.hydrology_utils import haversine_km
from app.services.flood_intelligence.prediction_manager import calculate_speed_adjustment_factor


@dataclass
class GraphEdge:
    segment_id: str
    from_node: str
    to_node: str
    distance_km: float
    speed_limit_kmh: int
    elevation_m: float
    road_name: str
    highway_type: str
    depth_cm: float
    coords_latlng: List[List[float]]  # Oriented from_node -> to_node


@dataclass
class GraphLegResult:
    reachable: bool
    distance_km: float
    duration_min: float
    arc_cost_vnd: int
    max_depth_cm: float
    polyline_latlng: List[List[float]] = field(default_factory=list)
    street_names: List[str] = field(default_factory=list)
    edges_traversed: int = 0


class FloodAwareRoadGraph:
    """In-memory directed road graph with per-vehicle wading-aware Dijkstra routing."""

    def __init__(
        self,
        segments: List[RoadSegment],
        segment_depths: Dict[str, float],
        fallback_node_coords: Optional[Dict[str, List[float]]] = None,
    ):
        self.nodes: Dict[str, Tuple[float, float]] = {}  # node_id -> (lat, lng)
        self.adj: Dict[str, List[GraphEdge]] = {}
        self.edge_count: int = 0
        self.source_type: str = "EMPTY"
        self.main_component: Set[str] = set()

        has_osm = False
        for seg in segments:
            coords_lonlat = self._parse_geom(seg, fallback_node_coords)
            if not coords_lonlat or len(coords_lonlat) < 2:
                continue

            if getattr(seg, "source", "") == "OSM_REAL":
                has_osm = True

            latlng_fwd = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords_lonlat]
            u = seg.from_node
            v = seg.to_node
            self.nodes.setdefault(u, (latlng_fwd[0][0], latlng_fwd[0][1]))
            self.nodes.setdefault(v, (latlng_fwd[-1][0], latlng_fwd[-1][1]))

            key_str = f"{u}->{v}"
            depth_cm = float(
                segment_depths.get(seg.id, segment_depths.get(key_str, 0.0))
            )
            rname = (getattr(seg, "road_name", None) or "").strip()
            if not rname:
                rname = f"{u} - {v}"
            hw = (getattr(seg, "highway_type", None) or "secondary").strip()
            dist_km = max(0.03, float(seg.distance_km or 0.1))
            spd_kmh = max(20, int(seg.speed_limit_kmh or 40))

            fwd_edge = GraphEdge(
                segment_id=seg.id,
                from_node=u,
                to_node=v,
                distance_km=dist_km,
                speed_limit_kmh=spd_kmh,
                elevation_m=float(seg.elevation_m or 1.2),
                road_name=rname,
                highway_type=hw,
                depth_cm=round(depth_cm, 1),
                coords_latlng=latlng_fwd,
            )
            self.adj.setdefault(u, []).append(fwd_edge)
            self.edge_count += 1

            if not bool(getattr(seg, "oneway", False)):
                rev_edge = GraphEdge(
                    segment_id=seg.id,
                    from_node=v,
                    to_node=u,
                    distance_km=dist_km,
                    speed_limit_kmh=spd_kmh,
                    elevation_m=float(seg.elevation_m or 1.2),
                    road_name=rname,
                    highway_type=hw,
                    depth_cm=round(depth_cm, 1),
                    coords_latlng=list(reversed(latlng_fwd)),
                )
                self.adj.setdefault(v, []).append(rev_edge)

        self.source_type = "OSM_FLOOD_AWARE_DIJKSTRA" if has_osm else (
            "GRAPH_DIJKSTRA" if self.edge_count > 0 else "EMPTY"
        )
        self.main_component = self._compute_largest_component()

    @staticmethod
    def _parse_geom(
        seg: RoadSegment,
        fallback_node_coords: Optional[Dict[str, List[float]]] = None,
    ) -> Optional[List[List[float]]]:
        if seg.geom:
            try:
                parsed = json.loads(seg.geom)
                if isinstance(parsed, dict) and parsed.get("coordinates"):
                    return parsed["coordinates"]
                if isinstance(parsed, list) and len(parsed) >= 2:
                    return parsed
            except Exception:
                pass
        if fallback_node_coords:
            c1 = fallback_node_coords.get(seg.from_node)
            c2 = fallback_node_coords.get(seg.to_node)
            if c1 and c2:
                return [c1, c2]
        return None

    def _compute_largest_component(self) -> Set[str]:
        """Compute largest undirected connected component so snapped points are mutually reachable."""
        undir: Dict[str, Set[str]] = {}
        for u, edges in self.adj.items():
            for e in edges:
                undir.setdefault(u, set()).add(e.to_node)
                undir.setdefault(e.to_node, set()).add(u)
        visited: Set[str] = set()
        best: Set[str] = set()
        for n in undir:
            if n in visited:
                continue
            comp: Set[str] = set()
            stack = [n]
            while stack:
                cur = stack.pop()
                if cur in comp:
                    continue
                comp.add(cur)
                for nb in undir.get(cur, ()):
                    if nb not in comp:
                        stack.append(nb)
            visited |= comp
            if len(comp) > len(best):
                best = comp
        return best

    def is_usable_for_points(
        self,
        points: List[Tuple[float, float]],
        max_snap_km: float = 3.2,
    ) -> bool:
        """Verify graph has meaningful multi-path connectivity and covers all query points cleanly."""
        if len(self.main_component) < 4 or self.edge_count < 3:
            return False
        for lat, lng in points:
            _, snap_km = self.snap_point(lat, lng)
            if snap_km > max_snap_km:
                return False
        return True

    def snap_point(self, lat: float, lng: float) -> Tuple[Optional[str], float]:
        """Snap a WGS84 coordinate to the nearest intersection node inside the largest connected component."""
        candidates = self.main_component if self.main_component else set(self.nodes.keys())
        best_node: Optional[str] = None
        best_dist = 999999.0
        for nid in candidates:
            nlat, nlng = self.nodes[nid]
            d = haversine_km(lat, lng, nlat, nlng)
            if d < best_dist:
                best_dist = d
                best_node = nid
        return best_node, round(best_dist, 3)

    @staticmethod
    def _edge_impedance(
        edge: GraphEdge,
        vehicle_wading_cm: float,
        fuel_rate_l_per_100km: float,
        hourly_cost_vnd: int,
        dry_mode: bool,
    ) -> Tuple[float, float]:
        """
        Compute (cost_vnd, duration_min) for traversing `edge` with a vehicle having `vehicle_wading_cm`.
        Any edge deeper than `vehicle_wading_cm` receives a 500M VND hard flood wall so Dijkstra
        routes strictly around red/impassable flooded streets onto safe parallel arteries.
        """
        eff_depth = 0.0 if dry_mode else edge.depth_cm
        v_factor = calculate_speed_adjustment_factor(eff_depth)
        eff_speed_kmh = max(8.0, float(edge.speed_limit_kmh) * v_factor)
        dur_min = (edge.distance_km / eff_speed_kmh) * 60.0

        fuel_vnd = edge.distance_km * (fuel_rate_l_per_100km / 100.0) * 22500.0
        time_vnd = (dur_min / 60.0) * float(hourly_cost_vnd)

        if dry_mode or eff_depth < 10.0:
            flood_pen = 0.0
        elif eff_depth <= vehicle_wading_cm * 0.70:
            # Mild shallow water preference: favors dry parallel arterials if detour is short
            flood_pen = eff_depth * 2500.0 * max(0.3, edge.distance_km)
        elif eff_depth <= vehicle_wading_cm:
            # Caution zone: strongly steers away onto dry/shallow streets
            p_st = calculate_p_stall(eff_depth, vehicle_wading_cm)
            flood_pen = (eff_depth * 35000.0 + p_st * 35_000_000.0) * max(0.4, edge.distance_km)
        else:
            # RED / EXCEEDS VEHICLE WADING DEPTH -> Virtual flood wall!
            flood_pen = 500_000_000.0 + eff_depth * 1_000_000.0

        return fuel_vnd + time_vnd + flood_pen, dur_min

    def single_source_dijkstra(
        self,
        start_node: str,
        vehicle_wading_cm: float,
        fuel_rate_l_per_100km: float = 11.5,
        hourly_cost_vnd: int = 150000,
        dry_mode: bool = False,
    ) -> Tuple[Dict[str, float], Dict[str, Tuple[str, GraphEdge]]]:
        """Run fast O((V+E) log V) Flood-Aware Dijkstra from `start_node`."""
        dist_cost: Dict[str, float] = {start_node: 0.0}
        prev: Dict[str, Tuple[str, GraphEdge]] = {}
        heap: List[Tuple[float, str]] = [(0.0, start_node)]

        while heap:
            cur_cost, u = heapq.heappop(heap)
            if cur_cost > dist_cost.get(u, math.inf):
                continue
            for edge in self.adj.get(u, ()):
                e_cost, _ = self._edge_impedance(
                    edge=edge,
                    vehicle_wading_cm=vehicle_wading_cm,
                    fuel_rate_l_per_100km=fuel_rate_l_per_100km,
                    hourly_cost_vnd=hourly_cost_vnd,
                    dry_mode=dry_mode,
                )
                nc = cur_cost + e_cost
                if nc < dist_cost.get(edge.to_node, math.inf):
                    dist_cost[edge.to_node] = nc
                    prev[edge.to_node] = (u, edge)
                    heapq.heappush(heap, (nc, edge.to_node))

        return dist_cost, prev

    def reconstruct_leg(
        self,
        src_latlng: Tuple[float, float],
        dst_latlng: Tuple[float, float],
        start_node: str,
        end_node: str,
        snap_start_km: float,
        snap_end_km: float,
        dist_cost: Dict[str, float],
        prev: Dict[str, Tuple[str, GraphEdge]],
        vehicle_wading_cm: float,
        fuel_rate_l_per_100km: float = 11.5,
        hourly_cost_vnd: int = 150000,
        dry_mode: bool = False,
        include_geometry: bool = False,
    ) -> GraphLegResult:
        """Reconstruct distance, duration, max flood depth, polyline, and real street names for one O-D leg."""
        if start_node == end_node:
            direct_km = max(0.05, haversine_km(src_latlng[0], src_latlng[1], dst_latlng[0], dst_latlng[1]) * 1.15)
            dur = (direct_km / 28.0) * 60.0
            cost = int(round(direct_km * (fuel_rate_l_per_100km / 100.0) * 22500.0 + (dur / 60.0) * hourly_cost_vnd))
            poly = [[round(src_latlng[0], 6), round(src_latlng[1], 6)], [round(dst_latlng[0], 6), round(dst_latlng[1], 6)]] if include_geometry else []
            return GraphLegResult(
                reachable=True,
                distance_km=round(direct_km, 2),
                duration_min=round(dur, 1),
                arc_cost_vnd=cost,
                max_depth_cm=0.0,
                polyline_latlng=poly,
                street_names=[],
                edges_traversed=0,
            )

        if end_node not in prev:
            return GraphLegResult(
                reachable=False,
                distance_km=999.0,
                duration_min=999.0,
                arc_cost_vnd=900_000_000,
                max_depth_cm=99.0,
            )

        # Trace back edges
        edges_path: List[GraphEdge] = []
        cur = end_node
        guard = 0
        while cur != start_node and cur in prev and guard < 1000:
            p_node, edge = prev[cur]
            edges_path.append(edge)
            cur = p_node
            guard += 1
        edges_path.reverse()

        # Sum true street metrics
        road_dist_km = 0.0
        road_dur_min = 0.0
        max_depth = 0.0
        street_names: List[str] = []
        seen_names: Set[str] = set()
        poly: List[List[float]] = []

        if include_geometry:
            poly.append([round(src_latlng[0], 6), round(src_latlng[1], 6)])

        for edge in edges_path:
            road_dist_km += edge.distance_km
            _, e_dur = self._edge_impedance(
                edge=edge,
                vehicle_wading_cm=vehicle_wading_cm,
                fuel_rate_l_per_100km=fuel_rate_l_per_100km,
                hourly_cost_vnd=hourly_cost_vnd,
                dry_mode=dry_mode,
            )
            road_dur_min += e_dur
            eff_d = 0.0 if dry_mode else edge.depth_cm
            if eff_d > max_depth:
                max_depth = eff_d

            if edge.road_name and edge.road_name != "Đường nối khu vực" and edge.road_name not in seen_names:
                seen_names.add(edge.road_name)
                street_names.append(edge.road_name)

            if include_geometry:
                for pt in edge.coords_latlng:
                    if not poly or abs(poly[-1][0] - pt[0]) > 1e-5 or abs(poly[-1][1] - pt[1]) > 1e-5:
                        poly.append(pt)

        if include_geometry:
            end_pt = [round(dst_latlng[0], 6), round(dst_latlng[1], 6)]
            if not poly or abs(poly[-1][0] - end_pt[0]) > 1e-5 or abs(poly[-1][1] - end_pt[1]) > 1e-5:
                poly.append(end_pt)

        # Add last-mile driveway snap connectors (from customer gate to snapped arterial intersection)
        connector_km = (snap_start_km + snap_end_km) * 1.15
        connector_dur = (connector_km / 25.0) * 60.0
        total_dist_km = round(max(0.15, road_dist_km + connector_km), 2)
        total_dur_min = round(max(1.0, road_dur_min + connector_dur), 1)
        total_cost = int(round(dist_cost[end_node] + connector_km * (fuel_rate_l_per_100km / 100.0) * 22500.0))

        return GraphLegResult(
            reachable=True,
            distance_km=total_dist_km,
            duration_min=total_dur_min,
            arc_cost_vnd=total_cost,
            max_depth_cm=round(max_depth, 1),
            polyline_latlng=poly,
            street_names=street_names,
            edges_traversed=len(edges_path),
        )

    def shortest_flood_aware_path(
        self,
        src_lat: float,
        src_lng: float,
        dst_lat: float,
        dst_lng: float,
        vehicle_wading_cm: float,
        fuel_rate_l_per_100km: float = 11.5,
        hourly_cost_vnd: int = 150000,
        dry_mode: bool = False,
    ) -> GraphLegResult:
        """Convenience helper for computing a single point-to-point Flood-Aware path with full geometry."""
        s_node, s_snap = self.snap_point(src_lat, src_lng)
        e_node, e_snap = self.snap_point(dst_lat, dst_lng)
        if not s_node or not e_node:
            return GraphLegResult(False, 999.0, 999.0, 900_000_000, 99.0)
        dist_cost, prev = self.single_source_dijkstra(
            start_node=s_node,
            vehicle_wading_cm=vehicle_wading_cm,
            fuel_rate_l_per_100km=fuel_rate_l_per_100km,
            hourly_cost_vnd=hourly_cost_vnd,
            dry_mode=dry_mode,
        )
        return self.reconstruct_leg(
            src_latlng=(src_lat, src_lng),
            dst_latlng=(dst_lat, dst_lng),
            start_node=s_node,
            end_node=e_node,
            snap_start_km=s_snap,
            snap_end_km=e_snap,
            dist_cost=dist_cost,
            prev=prev,
            vehicle_wading_cm=vehicle_wading_cm,
            fuel_rate_l_per_100km=fuel_rate_l_per_100km,
            hourly_cost_vnd=hourly_cost_vnd,
            dry_mode=dry_mode,
            include_geometry=True,
        )
