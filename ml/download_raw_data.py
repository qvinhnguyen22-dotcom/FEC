# -*- coding: utf-8 -*-
"""
Phase 1 - Step 1: Download & Extract 100% REAL Raw Datasets from IRD Dataverse & Open-Meteo APIs.
Saves all raw data as separate CSV files inside C:\\FEC_PROJECT\\data\\raw\\.
STRICT RULE: Zero synthetic fallback. If any API or file download fails, abort immediately with error.
"""

import os
import sys
import math
import time
import json
import struct
import sqlite3
import httpx
import pandas as pd
import numpy as np

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW_DIR = os.path.join(PROJECT_ROOT, "data", "raw")
os.makedirs(RAW_DIR, exist_ok=True)

IRD_BASE_URL = "https://dataverse.ird.fr/api/access/datafile/"
IRD_FILES = {
    "HCMC_Floods_BDD.gpkg": "50143",
    "HCMC_water.gpkg": "50145",
    "industrial_zones_verified.gpkg": "50141",
    "HCMC_Roads.gpkg": "50139",
    "ReadMe_10_23708_8Y16HU.txt": "50151",
}


def utm48n_to_wgs84(easting: float, northing: float):
    """Exact WGS84 inverse Transverse Mercator conversion from EPSG:32648 (UTM Zone 48N) to (lat, lon)."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = 2 * f - f * f
    e_prime2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(105.0)  # Zone 48 central meridian

    x = easting - 500000.0
    y = northing

    M = y / k0
    mu = M / (a * (1.0 - e2 / 4.0 - 3.0 * e2 * e2 / 64.0 - 5.0 * (e2 ** 3) / 256.0))
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))

    phi1 = (
        mu
        + (3.0 * e1 / 2.0 - 27.0 * (e1 ** 3) / 32.0) * math.sin(2.0 * mu)
        + (21.0 * e1 * e1 / 16.0 - 55.0 * (e1 ** 4) / 32.0) * math.sin(4.0 * mu)
        + (151.0 * (e1 ** 3) / 96.0) * math.sin(6.0 * mu)
        + (1097.0 * (e1 ** 4) / 512.0) * math.sin(8.0 * mu)
    )

    sin_phi1 = math.sin(phi1)
    cos_phi1 = math.cos(phi1)
    tan_phi1 = math.tan(phi1)

    N1 = a / math.sqrt(1.0 - e2 * sin_phi1 * sin_phi1)
    T1 = tan_phi1 * tan_phi1
    C1 = e_prime2 * cos_phi1 * cos_phi1
    R1 = a * (1.0 - e2) / ((1.0 - e2 * sin_phi1 * sin_phi1) ** 1.5)
    D = x / (N1 * k0)

    lat = phi1 - (N1 * tan_phi1 / R1) * (
        D * D / 2.0
        - (5.0 + 3.0 * T1 + 10.0 * C1 - 4.0 * C1 * C1 - 9.0 * e_prime2) * (D ** 4) / 24.0
        + (61.0 + 90.0 * T1 + 298.0 * C1 + 45.0 * T1 * T1 - 252.0 * e_prime2 - 3.0 * C1 * C1) * (D ** 6) / 720.0
    )

    lon = lon0 + (
        D
        - (1.0 + 2.0 * T1 + C1) * (D ** 3) / 6.0
        + (5.0 - 2.0 * C1 + 28.0 * T1 - 3.0 * C1 * C1 + 8.0 * e_prime2 + 24.0 * T1 * T1) * (D ** 5) / 120.0
    ) / cos_phi1

    return round(math.degrees(lat), 6), round(math.degrees(lon), 6)


def _parse_wkb_coords(buf: bytes, offset: int = 0):
    """Recursively parse WKB geometry (Point, LineString, Polygon, Multi*, GeometryCollection) returning (coords_list, next_offset)."""
    endian = "<" if buf[offset] == 1 else ">"
    raw_type = struct.unpack_from(endian + "I", buf, offset + 1)[0]
    offset += 5
    has_z = bool(raw_type & 0x80000000) or (1000 <= (raw_type & 0xFFFF) < 2000) or (3000 <= (raw_type & 0xFFFF) < 4000)
    has_m = bool(raw_type & 0x40000000) or (2000 <= (raw_type & 0xFFFF) < 4000)
    gtype = (raw_type & 0xFFFF) % 1000
    dim = 2 + (1 if has_z else 0) + (1 if has_m else 0)
    pt_fmt = endian + ("d" * dim)
    pt_size = 8 * dim

    coords = []
    if gtype == 1:  # Point
        vals = struct.unpack_from(pt_fmt, buf, offset)
        offset += pt_size
        if not (math.isnan(vals[0]) or math.isnan(vals[1])):
            coords.append((vals[0], vals[1]))
    elif gtype == 2:  # LineString
        npts = struct.unpack_from(endian + "I", buf, offset)[0]
        offset += 4
        for _ in range(npts):
            vals = struct.unpack_from(pt_fmt, buf, offset)
            offset += pt_size
            coords.append((vals[0], vals[1]))
    elif gtype == 3:  # Polygon
        nrings = struct.unpack_from(endian + "I", buf, offset)[0]
        offset += 4
        for _ in range(nrings):
            npts = struct.unpack_from(endian + "I", buf, offset)[0]
            offset += 4
            for _ in range(npts):
                vals = struct.unpack_from(pt_fmt, buf, offset)
                offset += pt_size
                coords.append((vals[0], vals[1]))
    elif gtype in (4, 5, 6, 7):  # MultiPoint, MultiLineString, MultiPolygon, GeometryCollection
        ngeoms = struct.unpack_from(endian + "I", buf, offset)[0]
        offset += 4
        for _ in range(ngeoms):
            sub_coords, offset = _parse_wkb_coords(buf, offset)
            coords.extend(sub_coords)
    else:
        raise ValueError(f"Unsupported WKB geometry type: {gtype} (raw={raw_type})")
    return coords, offset


def parse_gpkg_geom_centroid(blob: bytes):
    """Extract centroid (utm_x, utm_y) and bounding box (minx, maxx, miny, maxy) from GeoPackage binary geometry."""
    if not blob or len(blob) < 8 or blob[:2] != b"GP":
        raise ValueError("Invalid GeoPackage geometry blob")
    flags = blob[3]
    endian_hdr = "<" if (flags & 0x01) else ">"
    env_ind = (flags >> 1) & 0x07
    env_bytes = {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env_ind]
    if env_ind >= 1:
        minx, maxx, miny, maxy = struct.unpack_from(endian_hdr + "dddd", blob, 8)
        cx, cy = 0.5 * (minx + maxx), 0.5 * (miny + maxy)
        return cx, cy, minx, maxx, miny, maxy
    wkb_offset = 8 + env_bytes
    coords, _ = _parse_wkb_coords(blob, wkb_offset)
    if not coords:
        raise ValueError("Empty coordinate list in WKB geometry")
    xs = [p[0] for p in coords]
    ys = [p[1] for p in coords]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    cx, cy = 0.5 * (minx + maxx), 0.5 * (miny + maxy)
    return cx, cy, minx, maxx, miny, maxy


def download_ird_files():
    import tempfile
    import shutil
    print("=== 1. DOWNLOADING RAW IRD DATAVERSE FILES (doi:10.23708/8Y16HU) ===")
    tmp_dir = tempfile.gettempdir()
    tmp_aliases = {
        "HCMC_Floods_BDD.gpkg": ["HCMC_Floods_BDD.gpkg", "hcmc_floods_bdd.gpkg"],
        "HCMC_water.gpkg": ["HCMC_water.gpkg"],
        "industrial_zones_verified.gpkg": ["industrial_zones_verified.gpkg", "iz.gpkg"],
        "HCMC_Roads.gpkg": ["HCMC_Roads.gpkg"],
        "ReadMe_10_23708_8Y16HU.txt": ["ReadMe_10_23708_8Y16HU.txt"],
    }
    for fname, fid in IRD_FILES.items():
        out_path = os.path.join(RAW_DIR, fname)
        if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            # Check if already downloaded from IRD to system temp in this session
            for alias in tmp_aliases.get(fname, []):
                cand = os.path.join(tmp_dir, alias)
                if os.path.exists(cand) and os.path.getsize(cand) > 0:
                    shutil.copyfile(cand, out_path)
                    break
        if not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
            url = f"{IRD_BASE_URL}{fid}"
            print(f"  Downloading {fname} from {url} ...")
            last_err = None
            for attempt in range(1, 4):
                try:
                    with httpx.Client(timeout=45.0, follow_redirects=True, headers={"Connection": "close"}) as client:
                        resp = client.get(url)
                        resp.raise_for_status()
                        with open(out_path, "wb") as f:
                            f.write(resp.content)
                    last_err = None
                    break
                except Exception as e:
                    last_err = e
                    print(f"    Retry {attempt}/3 after HTTP error: {e}")
                    time.sleep(1.5 * attempt)
            if last_err is not None:
                raise RuntimeError(f"Failed to download {fname} from IRD Dataverse: {last_err}")
        print(f"  [OK] {fname} ({os.path.getsize(out_path):,} bytes)")


def extract_ird_csvs():
    print("\n=== 2. EXTRACTING IRD GEOPACKAGES TO RAW CSV FILES ===")

    # 2.1 Extract HCMC_water.gpkg (2,430 water bodies) first so we can compute exact distance to canal/river
    water_gpkg = os.path.join(RAW_DIR, "HCMC_water.gpkg")
    conn_w = sqlite3.connect(water_gpkg)
    cur_w = conn_w.cursor()
    w_rows = cur_w.execute(
        'SELECT OBJECTID, Shape, osm_id, code, fclass, name FROM "Rivers__main_canals_and_water_bodies"'
    ).fetchall()
    conn_w.close()

    water_records = []
    water_segments_deg = []  # (cx_lon, cy_lat, min_lon, max_lon, min_lat, max_lat, fclass, clean_name) in EPSG:4326
    for obj_id, blob, osm_id, code, fclass, name in w_rows:
        cx_lon, cy_lat, min_lon, max_lon, min_lat, max_lat = parse_gpkg_geom_centroid(blob)
        clean_name = (name or "").strip()
        water_records.append({
            "object_id": obj_id,
            "osm_id": osm_id,
            "code": code,
            "fclass": fclass,
            "name": clean_name,
            "min_lng": round(min_lon, 6),
            "max_lng": round(max_lon, 6),
            "min_lat": round(min_lat, 6),
            "max_lat": round(max_lat, 6),
            "lat": round(cy_lat, 6),
            "lng": round(cx_lon, 6),
        })
        water_segments_deg.append((cx_lon, cy_lat, min_lon, max_lon, min_lat, max_lat, fclass, clean_name))

    df_water = pd.DataFrame(water_records)
    water_csv = os.path.join(RAW_DIR, "ird_hcmc_water_bodies_2430.csv")
    df_water.to_csv(water_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_water)} rows -> {water_csv}")

    # Prepare vectorized arrays for point-to-water-envelope distance in meters (from EPSG:4326 lon/lat at HCMC 10.75N)
    w_min_lon = np.array([w[2] for w in water_segments_deg])
    w_max_lon = np.array([w[3] for w in water_segments_deg])
    w_min_lat = np.array([w[4] for w in water_segments_deg])
    w_max_lat = np.array([w[5] for w in water_segments_deg])
    METERS_PER_DEG_LAT = 110600.0
    METERS_PER_DEG_LON = 109365.0  # 111320 * cos(10.75 deg)

    def nearest_water_dist_m(p_lat: float, p_lon: float):
        dx_m = np.maximum(0.0, np.maximum(w_min_lon - p_lon, p_lon - w_max_lon)) * METERS_PER_DEG_LON
        dy_m = np.maximum(0.0, np.maximum(w_min_lat - p_lat, p_lat - w_max_lat)) * METERS_PER_DEG_LAT
        dists = np.hypot(dx_m, dy_m)
        idx = int(np.argmin(dists))
        return round(float(dists[idx]), 1), water_segments_deg[idx][6], water_segments_deg[idx][7]

    # 2.2 Extract HCMC_Floods_BDD.gpkg (425 flood observations, srs_id=9210 UTM 48N)
    flood_gpkg = os.path.join(RAW_DIR, "HCMC_Floods_BDD.gpkg")
    conn_f = sqlite3.connect(flood_gpkg)
    cur_f = conn_f.cursor()
    f_cols = [c[1] for c in cur_f.execute('PRAGMA table_info("Flood_event_locations")').fetchall()]
    f_rows = cur_f.execute('SELECT * FROM "Flood_event_locations"').fetchall()
    conn_f.close()

    flood_records = []
    for row in f_rows:
        rec = dict(zip(f_cols, row))
        blob = rec.pop("Shape")
        cx, cy, _, _, _, _ = parse_gpkg_geom_centroid(blob)
        lat, lon = utm48n_to_wgs84(cx, cy)
        dist_w, w_class, w_name = nearest_water_dist_m(lat, lon)
        rec["utm_x"] = round(cx, 2)
        rec["utm_y"] = round(cy, 2)
        rec["lat"] = lat
        rec["lng"] = lon
        rec["dist_to_water_m"] = dist_w
        rec["nearest_water_fclass"] = w_class
        rec["nearest_water_name"] = w_name
        # Parse clean YYYY-MM-DD if Date is present
        raw_date = rec.get("Date")
        rec["date_iso"] = str(raw_date)[:10] if raw_date and len(str(raw_date)) >= 10 else ""
        flood_records.append(rec)

    df_floods = pd.DataFrame(flood_records)
    floods_csv = os.path.join(RAW_DIR, "ird_hcmc_flood_events_425.csv")
    df_floods.to_csv(floods_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_floods)} rows -> {floods_csv}")

    # 2.3 Extract industrial_zones_verified.gpkg (735 verified industrial zones/factories/ports, srs_id=4326 WGS84)
    iz_gpkg = os.path.join(RAW_DIR, "industrial_zones_verified.gpkg")
    conn_iz = sqlite3.connect(iz_gpkg)
    cur_iz = conn_iz.cursor()
    iz_cols = [c[1] for c in cur_iz.execute('PRAGMA table_info("osm_IZ_v2")').fetchall()]
    iz_rows = cur_iz.execute('SELECT * FROM "osm_IZ_v2"').fetchall()
    conn_iz.close()

    iz_records = []
    for row in iz_rows:
        rec = dict(zip(iz_cols, row))
        blob = rec.pop("geom")
        cx_lon, cy_lat, min_lon, max_lon, min_lat, max_lat = parse_gpkg_geom_centroid(blob)
        lat, lon = round(cy_lat, 6), round(cx_lon, 6)
        dist_w, _, _ = nearest_water_dist_m(lat, lon)
        rec["min_lng"] = round(min_lon, 6)
        rec["max_lng"] = round(max_lon, 6)
        rec["min_lat"] = round(min_lat, 6)
        rec["max_lat"] = round(max_lat, 6)
        rec["lat"] = lat
        rec["lng"] = lon
        rec["dist_to_water_m"] = dist_w
        iz_records.append(rec)

    df_iz = pd.DataFrame(iz_records)
    iz_csv = os.path.join(RAW_DIR, "ird_industrial_zones_735.csv")
    df_iz.to_csv(iz_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_iz)} rows -> {iz_csv}")

    # 2.4 Extract HCMC_Roads.gpkg (9 recurrent flood streets)
    roads_gpkg = os.path.join(RAW_DIR, "HCMC_Roads.gpkg")
    conn_r = sqlite3.connect(roads_gpkg)
    cur_r = conn_r.cursor()
    r_rows = cur_r.execute('SELECT OBJECTID, Shape, road_name, Mentioned_years FROM "Flood_recurrence_by_street"').fetchall()
    conn_r.close()

    road_records = []
    for obj_id, blob, rname, myears in r_rows:
        cx, cy, _, _, _, _ = parse_gpkg_geom_centroid(blob)
        lat, lon = utm48n_to_wgs84(cx, cy)
        road_records.append({
            "object_id": obj_id,
            "road_name": rname,
            "mentioned_years": myears,
            "utm_x": round(cx, 2),
            "utm_y": round(cy, 2),
            "lat": lat,
            "lng": lon,
        })
    df_roads = pd.DataFrame(road_records)
    roads_csv = os.path.join(RAW_DIR, "ird_flood_recurrence_streets_9.csv")
    df_roads.to_csv(roads_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_roads)} rows -> {roads_csv}")

    return df_floods


def fetch_open_meteo_dem(df_floods: pd.DataFrame):
    print("\n=== 3. FETCHING REAL DEM ELEVATION FROM OPEN-METEO ELEVATION API ===")
    lats = df_floods["lat"].tolist()
    lngs = df_floods["lng"].tolist()
    elevations = []

    with httpx.Client(timeout=20.0) as client:
        batch_size = 80
        for i in range(0, len(lats), batch_size):
            b_lats = ",".join(f"{x:.6f}" for x in lats[i:i + batch_size])
            b_lngs = ",".join(f"{x:.6f}" for x in lngs[i:i + batch_size])
            url = f"https://api.open-meteo.com/v1/elevation?latitude={b_lats}&longitude={b_lngs}"
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
            if "elevation" not in data or len(data["elevation"]) != len(lats[i:i + batch_size]):
                raise RuntimeError(f"Open-Meteo Elevation API returned invalid payload: {data}")
            elevations.extend(data["elevation"])
            print(f"  Batch {i // batch_size + 1}: fetched {len(data['elevation'])} elevations")

    df_dem = pd.DataFrame({
        "OBJECTID": df_floods["OBJECTID"],
        "Obs_id": df_floods["Obs_id"],
        "lat": df_floods["lat"],
        "lng": df_floods["lng"],
        "elevation_dem_m": elevations,
    })
    dem_csv = os.path.join(RAW_DIR, "open_meteo_dem_elevations_425.csv")
    df_dem.to_csv(dem_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_dem)} rows -> {dem_csv}")
    return df_dem


def fetch_open_meteo_historical_era5():
    print("\n=== 4. FETCHING REAL HOURLY RAIN & SOIL MOISTURE (2002-2026) FROM OPEN-METEO ERA5 ARCHIVE ===")
    # Center of HCMC urban core (District 1 / District 7 / Bình Thạnh corridor)
    lat_hcmc, lon_hcmc = 10.7626, 106.7000
    # Fetch in 4-year chunks from 2002-01-01 to 2026-06-30 to stay well within Open-Meteo rate & payload limits
    chunks = [
        ("2002-01-01", "2006-12-31"),
        ("2007-01-01", "2011-12-31"),
        ("2012-01-01", "2016-12-31"),
        ("2017-01-01", "2021-12-31"),
        ("2022-01-01", "2026-06-20"),
    ]

    all_daily_summaries = []
    with httpx.Client(timeout=45.0) as client:
        for start_d, end_d in chunks:
            url = (
                f"https://archive-api.open-meteo.com/v1/archive"
                f"?latitude={lat_hcmc}&longitude={lon_hcmc}"
                f"&start_date={start_d}&end_date={end_d}"
                f"&hourly=rain,precipitation,soil_moisture_0_to_7cm"
                f"&timezone=Asia%2FHo_Chi_Minh"
            )
            print(f"  Fetching ERA5 hourly {start_d} .. {end_d} ...")
            resp = client.get(url)
            if resp.status_code != 200:
                raise RuntimeError(
                    f"Open-Meteo Archive API failed for {start_d}..{end_d}: HTTP {resp.status_code} - {resp.text[:300]}"
                )
            payload = resp.json()
            hourly = payload.get("hourly", {})
            times = hourly.get("time", [])
            rain = hourly.get("rain", [])
            precip = hourly.get("precipitation", [])
            sm = hourly.get("soil_moisture_0_to_7cm", [])
            if not times:
                raise RuntimeError(f"Empty hourly time series returned for {start_d}..{end_d}")

            df_h = pd.DataFrame({
                "timestamp": times,
                "date_iso": [t[:10] for t in times],
                "rain_mm": rain,
                "precip_mm": precip,
                "soil_moisture_0_to_7cm": sm,
            })
            # Replace None with 0.0 for rain, forward-fill soil moisture if needed
            df_h["rain_mm"] = pd.to_numeric(df_h["rain_mm"], errors="coerce").fillna(0.0)
            df_h["precip_mm"] = pd.to_numeric(df_h["precip_mm"], errors="coerce").fillna(0.0)
            df_h["soil_moisture_0_to_7cm"] = pd.to_numeric(df_h["soil_moisture_0_to_7cm"], errors="coerce")

            # Rolling 3h and 6h rain accumulations across continuous hourly timestamps
            df_h["rain_3h_roll_mm"] = df_h["rain_mm"].rolling(3, min_periods=1).sum()
            df_h["rain_6h_roll_mm"] = df_h["rain_mm"].rolling(6, min_periods=1).sum()

            # Aggregate per day (Asia/Ho_Chi_Minh local date)
            grp = df_h.groupby("date_iso", as_index=False).agg(
                rain_1h_max_mm=("rain_mm", "max"),
                rain_3h_max_mm=("rain_3h_roll_mm", "max"),
                rain_6h_max_mm=("rain_6h_roll_mm", "max"),
                rain_24h_sum_mm=("rain_mm", "sum"),
                precip_24h_sum_mm=("precip_mm", "sum"),
                soil_moisture_mean=("soil_moisture_0_to_7cm", "mean"),
                soil_moisture_max=("soil_moisture_0_to_7cm", "max"),
            )
            all_daily_summaries.append(grp)
            print(f"    -> aggregated {len(grp)} days (max 24h rain: {grp['rain_24h_sum_mm'].max():.1f} mm)")
            time.sleep(0.4)

    df_era5_daily = pd.concat(all_daily_summaries, ignore_index=True)
    # Add antecedent rainfall (previous 1-day and 3-day cumulative rainfall)
    df_era5_daily["rain_prev_1d_mm"] = df_era5_daily["rain_24h_sum_mm"].shift(1).fillna(0.0)
    df_era5_daily["rain_prev_3d_mm"] = df_era5_daily["rain_24h_sum_mm"].shift(1).rolling(3, min_periods=1).sum().fillna(0.0)

    era5_csv = os.path.join(RAW_DIR, "open_meteo_era5_hcmc_daily_2002_2026.csv")
    df_era5_daily.to_csv(era5_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_era5_daily):,} daily meteorological records -> {era5_csv}")
    return df_era5_daily


def fetch_open_meteo_live_forecast():
    print("\n=== 5. FETCHING LIVE HOURLY FORECAST FROM OPEN-METEO FORECAST API ===")
    lat_q7, lon_q7 = 10.7380, 106.7250
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat_q7}&longitude={lon_q7}"
        f"&hourly=rain,precipitation,soil_moisture_0_to_1cm,soil_moisture_1_to_3cm"
        f"&forecast_days=3&timezone=Asia%2FHo_Chi_Minh"
    )
    with httpx.Client(timeout=20.0) as client:
        resp = client.get(url)
        resp.raise_for_status()
        payload = resp.json()

    hourly = payload.get("hourly", {})
    df_fc = pd.DataFrame({
        "timestamp": hourly.get("time", []),
        "rain_mm": hourly.get("rain", []),
        "precipitation_mm": hourly.get("precipitation", []),
        "soil_moisture_0_to_1cm": hourly.get("soil_moisture_0_to_1cm", []),
        "soil_moisture_1_to_3cm": hourly.get("soil_moisture_1_to_3cm", []),
    })
    if df_fc.empty:
        raise RuntimeError("Open-Meteo Forecast API returned empty forecast dataframe.")
    fc_csv = os.path.join(RAW_DIR, "open_meteo_live_forecast_q7.csv")
    df_fc.to_csv(fc_csv, index=False, encoding="utf-8-sig")
    print(f"  [OK] Saved {len(df_fc)} hourly forecast rows -> {fc_csv}")


if __name__ == "__main__":
    download_ird_files()
    df_floods = extract_ird_csvs()
    fetch_open_meteo_dem(df_floods)
    fetch_open_meteo_historical_era5()
    fetch_open_meteo_live_forecast()
    print("\n=== ALL RAW DATA DOWNLOADED & SAVED SUCCESSFULLY TO data/raw/ ===")
