# -*- coding: utf-8 -*-
"""Real Street-Network Geometry Service via OSRM with In-Memory Cache & Offline Fallback.

Resolves real street-following driving polylines (bridges, boulevards, arterial streets)
for any WGS84 waypoint sequence uploaded via Data Center — eliminating straight-line
river/building crossings on the Tactical Map.
"""

import json
import os
import sys
import urllib.request
from typing import Dict, List, Tuple, Any


# In-memory cache: rounded coordinate tuple key -> {"coords": [[lat, lng], ...], "distance_km": float, "source": str}
_STREET_ROUTE_CACHE: Dict[str, Dict[str, Any]] = {}
_OSRM_BASE = "https://router.project-osrm.org/route/v1/driving"


def _cache_key(points: List[List[float]]) -> str:
    return ";".join(f"{round(float(p[1]), 4)},{round(float(p[0]), 4)}" for p in points)


def fetch_street_route_geometry(
    points: List[List[float]],
    timeout_sec: float = 3.5,
) -> Dict[str, Any]:
    """
    Fetch real road-following geometry for an ordered list of [lat, lng] waypoints.
    Returns:
        {
            "coords": [[lat, lng], ...],
            "distance_km": float | None,
            "source": "OSRM_REAL_STREET" | "WAYPOINT_FALLBACK",
        }
    """
    clean_pts: List[List[float]] = []
    for p in points:
        if not isinstance(p, (list, tuple)) or len(p) < 2:
            continue
        lat, lng = float(p[0]), float(p[1])
        # Collapse consecutive identical waypoints so OSRM doesn't fail on zero-length legs
        if clean_pts and abs(clean_pts[-1][0] - lat) < 1e-5 and abs(clean_pts[-1][1] - lng) < 1e-5:
            continue
        clean_pts.append([lat, lng])

    if len(clean_pts) < 2:
        return {"coords": clean_pts, "distance_km": 0.0, "source": "WAYPOINT_FALLBACK"}

    key = _cache_key(clean_pts)
    if key in _STREET_ROUTE_CACHE:
        return _STREET_ROUTE_CACHE[key]

    # Never make live external OSRM HTTP calls during offline pytest runs
    if "pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST"):
        return {"coords": clean_pts, "distance_km": None, "source": "WAYPOINT_FALLBACK"}

    try:
        coord_path = ";".join(f"{p[1]:.5f},{p[0]:.5f}" for p in clean_pts)
        url = f"{_OSRM_BASE}/{coord_path}?overview=full&geometries=geojson"
        req = urllib.request.Request(url, headers={"User-Agent": "FEC-2.1-Tactical-GIS/1.0"})
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status == 200:
                payload = json.loads(resp.read().decode("utf-8"))
                routes = payload.get("routes") or []
                if routes:
                    geom = routes[0].get("geometry") or {}
                    coords_lonlat = geom.get("coordinates") or []
                    if len(coords_lonlat) >= 2:
                        # Convert GeoJSON [lng, lat] -> Leaflet [lat, lng]
                        latlngs = [[round(float(c[1]), 6), round(float(c[0]), 6)] for c in coords_lonlat]
                        dist_km = round(float(routes[0].get("distance", 0.0)) / 1000.0, 2)
                        res = {
                            "coords": latlngs,
                            "distance_km": dist_km,
                            "source": "OSRM_REAL_STREET",
                        }
                        if len(_STREET_ROUTE_CACHE) > 256:
                            _STREET_ROUTE_CACHE.clear()
                        _STREET_ROUTE_CACHE[key] = res
                        return res
    except Exception:
        pass

    return {"coords": clean_pts, "distance_km": None, "source": "WAYPOINT_FALLBACK"}
