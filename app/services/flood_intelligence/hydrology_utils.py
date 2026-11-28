# -*- coding: utf-8 -*-
"""Data-Agnostic Spatial Hydrology & Cluster Resource Scoping Utilities.

Provides a Single Source of Truth for:
- Haversine great-circle distance
- Distance to major HCMC tidal rivers (Saigon, Nha Be, Dong Nai, Kenh Te)
- Smooth exponential tidal attenuation factor exp(-d_river / 8.0 km)
- Effective surface/facility flood depth separating tidal surge + pluvial ponding
- Explicit temporal flood wave centered at peak_flood_hour
- Dataset/cluster-scoped deduplicated EmergencyStation discovery
"""

import math
from typing import List, Optional, Tuple, Any
from sqlalchemy.orm import Session

from app.models.schema import EmergencyStation, Facility


# Major HCMC tidal river axes (list of polylines of (lat, lng))
HCMC_TIDAL_RIVERS: List[List[Tuple[float, float]]] = [
    # Saigon River (north Thủ Đức -> downtown -> Q7 Tân Thuận -> Nhà Bè)
    [
        (10.8950, 106.7050),
        (10.8420, 106.7220),
        (10.8050, 106.7320),
        (10.7780, 106.7090),
        (10.7590, 106.7310),
        (10.7350, 106.7480),
        (10.6950, 106.7550),
        (10.6250, 106.7620),
    ],
    # Đồng Nai / Nhà Bè / Soài Rạp corridor (Long Bình -> Cát Lái -> Hiệp Phước)
    [
        (10.8750, 106.8420),
        (10.8200, 106.8250),
        (10.7680, 106.7980),
        (10.7350, 106.7620),
        (10.6300, 106.7620),
    ],
    # Kênh Tẻ / Rạch Đỉa corridor (Q7 - Q4 - Nhà Bè)
    [
        (10.7580, 106.6920),
        (10.7575, 106.7120),
        (10.7570, 106.7290),
    ],
]


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in kilometers."""
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlng = math.radians(lng2 - lng1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlng / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return r * c


def _point_to_segment_km(
    lat: float,
    lng: float,
    a: Tuple[float, float],
    b: Tuple[float, float],
) -> float:
    """Approximate minimum distance in km from point (lat, lng) to segment a-b."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom <= 1e-12:
        return haversine_km(lat, lng, ax, ay)
    t = max(0.0, min(1.0, ((lat - ax) * dx + (lng - ay) * dy) / denom))
    proj_lat = ax + t * dx
    proj_lng = ay + t * dy
    return haversine_km(lat, lng, proj_lat, proj_lng)


def calculate_distance_to_river_km(lat: float, lng: float) -> float:
    """Minimum distance in km from (lat, lng) to the major HCMC tidal river network."""
    best = 999.0
    for poly in HCMC_TIDAL_RIVERS:
        for idx in range(len(poly) - 1):
            d = _point_to_segment_km(lat, lng, poly[idx], poly[idx + 1])
            if d < best:
                best = d
    return round(best, 3)


def calculate_tidal_attenuation(lat: float, lng: float) -> float:
    """
    Smooth exponential attenuation of Phu An tidal surge with distance from main rivers:
      - Riverfront (0 - 1.5 km, e.g. Q7, Cat Lai, Truong Tho): ~0.83 - 1.00
      - Mid-urban (3 - 6 km, e.g. Linh Trung): ~0.47 - 0.69
      - Inland urban (10 - 14 km, e.g. Binh Tan, Vinh Loc): ~0.25 - 0.30
      - External basin (> 30 km, e.g. uploaded Can Tho / Binh Duong dataset): neutral 0.55
    """
    d_km = calculate_distance_to_river_km(lat, lng)
    if d_km > 30.0:
        return 0.55
    return round(max(0.25, min(1.0, math.exp(-d_km / 8.0))), 3)


def calculate_effective_flood_depth_cm(
    rainfall_3h_mm: float,
    peak_tide_m: float,
    lat: float,
    lng: float,
    elevation_m: float = 1.2,
    ground_offset_cm: float = 0.0,
) -> float:
    """
    Compute physically consistent net water depth (cm) at any uploaded WGS84 location:
      surface_depth = tidal_head(elev, tide) * tidal_attenuation(lat, lng)
                    + pluvial_ponding(rainfall_3h, elev)
      net_depth     = max(0, surface_depth - ground_offset_cm)
    """
    rain = max(0.0, float(rainfall_3h_mm or 0.0))
    tide = float(peak_tide_m or 1.2)
    elev = float(elevation_m if elevation_m is not None else 1.2)
    offset = max(0.0, float(ground_offset_cm or 0.0))

    tide_factor = calculate_tidal_attenuation(lat, lng)
    tidal_head_cm = max(0.0, (tide - elev) * 100.0) * tide_factor

    # Pluvial urban ponding scales with rainfall intensity and inversely with local terrain elevation
    rain_relief = max(0.50, min(1.45, (1.85 - elev) / 0.70))
    pluvial_cm = ((rain / 80.0) * 16.0 * rain_relief) if rain >= 2.0 else 0.0

    # Dry-day calm tide guard (< 5mm rain and <= 1.35m tide)
    if rain < 5.0 and tide <= 1.35:
        return 0.0

    surface_depth = tidal_head_cm + pluvial_cm
    return round(max(0.0, surface_depth - offset), 1)


def calculate_time_wave_factor(hour_of_day: float, peak_flood_hour: float = 17.0) -> float:
    """Gaussian temporal wave factor in [0.28, 1.0] peaking at peak_flood_hour."""
    delta = float(hour_of_day) - float(peak_flood_hour)
    return round(max(0.28, min(1.0, math.exp(-((delta / 2.2) ** 2)))), 3)


def infer_peak_flood_hour(scenario: Any, orders: Optional[List[Any]] = None) -> float:
    """
    Resolve explicit scenario.peak_flood_hour; if orders are concentrated in a different
    operational shift (e.g. morning 07:00-12:00 vs afternoon 15:00-19:00), align tidal/storm
    window coherently when scenario uses default 17.0.
    """
    sc_peak = getattr(scenario, "peak_flood_hour", None)
    if sc_peak is not None and abs(float(sc_peak) - 17.0) > 0.01:
        return float(sc_peak)
    if orders:
        mids = [
            (float(o.time_window_start_hour) + float(o.time_window_end_hour)) / 2.0
            for o in orders
            if getattr(o, "time_window_start_hour", None) is not None
        ]
        if mids:
            avg_h = sum(mids) / len(mids)
            if avg_h < 13.0:
                return 8.75  # Morning storm/tide surge window (08:45) matching 06:45-13:00 shift
    return float(sc_peak) if sc_peak is not None else 17.0


def resolve_cluster_emergency_stations(
    db: Session,
    dataset_version_id: Optional[str],
    facilities: List[Facility],
    radius_km: float = 15.0,
) -> Tuple[List[EmergencyStation], int, int]:
    """
    Discover deduplicated EmergencyStations serving the active dataset/cluster:
      1. Prefer stations explicitly tagged with dataset_version_id.
      2. Otherwise match stations within `radius_km` of the active facilities' centroid.
      3. Deduplicate by (name, round(lat, 3), round(lng, 3)) so duplicate DB rows never inflate totals.
    Returns: (stations, total_mobile_pumps, total_workers)
    """
    candidates: List[EmergencyStation] = []
    if dataset_version_id:
        candidates = (
            db.query(EmergencyStation)
            .filter(EmergencyStation.dataset_version_id == dataset_version_id)
            .all()
        )

    if not candidates:
        all_stations = db.query(EmergencyStation).all()
        if facilities and all_stations:
            c_lat = sum(float(f.lat) for f in facilities) / len(facilities)
            c_lng = sum(float(f.lng) for f in facilities) / len(facilities)
            nearby = [
                s for s in all_stations
                if haversine_km(c_lat, c_lng, float(s.lat), float(s.lng)) <= radius_km
            ]
            candidates = nearby if nearby else []
        else:
            candidates = all_stations

    seen = set()
    unique_stations: List[EmergencyStation] = []
    for st in candidates:
        key = (str(st.name).strip(), round(float(st.lat), 3), round(float(st.lng), 3))
        if key in seen:
            continue
        seen.add(key)
        unique_stations.append(st)

    total_pumps = sum(int(s.mobile_pumps_count or 0) for s in unique_stations)
    total_workers = sum(int(s.response_teams_count or 0) * 4 for s in unique_stations)
    return unique_stations, total_pumps, total_workers
