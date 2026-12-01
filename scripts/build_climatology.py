#!/usr/bin/env python3
"""
North American Tropical Cyclone Climatology Build Pipeline
Builds precomputed intensity distributions, speed quantiles, and circular motion
statistics on a regular 1° × 1° grid (0°–70°N, 180°–30°W) for Atlantic and Pacific
basins across baseline eras and calendar decades.
"""

import argparse
from datetime import datetime, timezone
import json
import math
import os
import resource
import sys
import time
from typing import Any, Dict, List, Optional, Set, Tuple

# Ensure project root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import numpy as np
import pandas as pd

from climatology.geometry import (
    clip_segment_to_grid,
    great_circle_distance_nm,
    normalize_lon,
    CellPiece,
)
from climatology.parser import parse_hurdat2_file, compute_sha256, ObservationFix
from climatology.stats import (
    CATEGORIES,
    COMPASS_SECTORS,
    SPEED_BINS,
    compute_circular_mean_and_length,
    compute_compass_histogram,
    compute_intensity_stats,
    compute_shortest_50_arc,
    compute_speed_histogram,
    compute_speed_quantiles,
)

DOMAIN_LAT_MIN = 0
DOMAIN_LAT_MAX = 70
DOMAIN_LON_MIN = -180
DOMAIN_LON_MAX = -30
GRID_SHAPE = (70, 150)

BASELINE_WINDOWS = {
    "since_1851": {"start_year": 1851, "end_year": 2025, "label": "Full Historical HURDAT2 Record"},
    "since_1944": {"start_year": 1944, "end_year": 2025, "label": "Aircraft Reconnaissance Era"},
    "since_1966": {"start_year": 1966, "end_year": 2025, "label": "Satellite Era"},
}

ERA_LABELS = {
    "atlantic": {
        "since_1851": "Full Historical HURDAT2 Record (1851–2025)",
        "since_1944": "Aircraft Reconnaissance Era (1944–2025)",
        "since_1966": "Satellite Era (1966–2025)",
    },
    "pacific": {
        "since_1851": "Calendar Window (Coverage begins 1949–2025)",
        "since_1944": "Calendar Window (Coverage begins 1949–2025)",
        "since_1966": "Satellite Era (1966–2025)",
    },
}


class SegmentPieceRecord:
    __slots__ = (
        "storm_id",
        "t_start",
        "t_end",
        "lat_idx",
        "lon_idx",
        "dt_hours",
        "speed_kt",
        "heading_deg",
    )

    def __init__(
        self,
        storm_id: str,
        t_start: datetime,
        t_end: datetime,
        lat_idx: int,
        lon_idx: int,
        dt_hours: float,
        speed_kt: float,
        heading_deg: Optional[float],
    ):
        self.storm_id = storm_id
        self.t_start = t_start
        self.t_end = t_end
        self.lat_idx = lat_idx
        self.lon_idx = lon_idx
        self.dt_hours = dt_hours
        self.speed_kt = speed_kt
        self.heading_deg = heading_deg


class FixRecord:
    __slots__ = ("storm_id", "timestamp", "lat_idx", "lon_idx", "wind_kt")

    def __init__(
        self,
        storm_id: str,
        timestamp: datetime,
        lat_idx: int,
        lon_idx: int,
        wind_kt: float,
    ):
        self.storm_id = storm_id
        self.timestamp = timestamp
        self.lat_idx = lat_idx
        self.lon_idx = lon_idx
        self.wind_kt = wind_kt


def get_peak_memory_mb() -> float:
    """Return peak memory in megabytes for current process."""
    usage = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    if sys.platform == "darwin":
        return usage / (1024.0 * 1024.0)  # bytes on macOS
    return usage / 1024.0  # kilobytes on Linux


def build_climatology(
    atlantic_path: str,
    pacific_path: str,
    output_dir: str = "Storm_Data/final",
    include_decades: bool = True,
) -> Tuple[str, str, str]:
    """
    Execute full precomputation for Atlantic and Pacific HURDAT2 datasets.
    """
    t0 = time.perf_counter()
    os.makedirs(output_dir, exist_ok=True)

    print("=" * 75)
    print("Tropical Cyclone Climatology Precomputation Pipeline (HURDAT2 v1)")
    print("=" * 75)

    # 1. Parse and Audit Inputs
    print("\n--- 1. Parsing and Auditing Raw Inputs ---")
    atl_sha = compute_sha256(atlantic_path)
    pac_sha = compute_sha256(pacific_path)

    print(f"Atlantic File: {atlantic_path} ({os.path.getsize(atlantic_path):,} bytes)")
    print(f"  SHA-256: {atl_sha}")
    storms_atl, obs_atl, audit_atl = parse_hurdat2_file(atlantic_path)
    print(
        f"  Parsed {len(storms_atl):,} storms, {len(obs_atl):,} fixes "
        f"({audit_atl.eligible_tropical_fixes:,} eligible, {audit_atl.excluded_non_tropical_fixes:,} excluded)"
    )

    print(f"\nPacific File:  {pacific_path} ({os.path.getsize(pacific_path):,} bytes)")
    print(f"  SHA-256: {pac_sha}")
    storms_pac, obs_pac, audit_pac = parse_hurdat2_file(pacific_path)
    print(
        f"  Parsed {len(storms_pac):,} storms, {len(obs_pac):,} fixes "
        f"({audit_pac.eligible_tropical_fixes:,} eligible, {audit_pac.excluded_non_tropical_fixes:,} excluded)"
    )

    # 2. Extract Canonical Fixes and Segments
    print("\n--- 2. Extracting Canonical Fixes and Clipping Motion Segments ---")

    basins_data = {
        "atlantic": {"obs": obs_atl, "storms": storms_atl, "cov_start": 1851, "cov_end": 2025},
        "pacific": {"obs": obs_pac, "storms": storms_pac, "cov_start": 1949, "cov_end": 2025},
    }

    # Store canonical records per basin
    basin_fixes: Dict[str, List[FixRecord]] = {"atlantic": [], "pacific": []}
    basin_pieces: Dict[str, List[SegmentPieceRecord]] = {"atlantic": [], "pacific": []}

    for basin_name, b_data in basins_data.items():
        obs_list = b_data["obs"]
        # Group by storm_id
        storm_obs: Dict[str, List[ObservationFix]] = {}
        for o in obs_list:
            storm_obs.setdefault(o.storm_id, []).append(o)

        fixes_recorded = 0
        segments_clipped = 0
        pieces_generated = 0

        for storm_id, s_obs in storm_obs.items():
            # Sort chronologically
            s_obs.sort(key=lambda x: x.timestamp)

            # Intensity fixes
            for fix in s_obs:
                if fix.is_tropical and fix.is_valid_wind:
                    lat_idx = int(math.floor(fix.latitude))
                    lon_idx = int(math.floor(fix.longitude)) - DOMAIN_LON_MIN
                    if 0 <= lat_idx < GRID_SHAPE[0] and 0 <= lon_idx < GRID_SHAPE[1]:
                        basin_fixes[basin_name].append(
                            FixRecord(
                                storm_id=storm_id,
                                timestamp=fix.timestamp,
                                lat_idx=lat_idx,
                                lon_idx=lon_idx,
                                wind_kt=fix.wind_kt,
                            )
                        )
                        fixes_recorded += 1

            # Motion segments
            for i in range(len(s_obs) - 1):
                f1 = s_obs[i]
                f2 = s_obs[i + 1]

                # Both endpoints must have eligible tropical status (TD, TS, HU)
                if not (f1.is_tropical and f2.is_tropical):
                    continue

                dt_hours = (f2.timestamp - f1.timestamp).total_seconds() / 3600.0

                # Positive elapsed time and <= 6.0 hours gap limit
                if dt_hours <= 0.0 or dt_hours > 6.0:
                    continue

                segments_clipped += 1
                pieces = clip_segment_to_grid(
                    f1.latitude,
                    f1.longitude,
                    f2.latitude,
                    f2.longitude,
                    dt_hours=dt_hours,
                    domain_lat_min=DOMAIN_LAT_MIN,
                    domain_lat_max=DOMAIN_LAT_MAX,
                    domain_lon_min=DOMAIN_LON_MIN,
                    domain_lon_max=DOMAIN_LON_MAX,
                )

                dt_total_seconds = dt_hours * 3600.0
                for p in pieces:
                    if p.in_domain:
                        t_start = f1.timestamp + pd.Timedelta(seconds=p.s_start * dt_total_seconds)
                        t_end = f1.timestamp + pd.Timedelta(seconds=p.s_end * dt_total_seconds)
                        basin_pieces[basin_name].append(
                            SegmentPieceRecord(
                                storm_id=storm_id,
                                t_start=t_start,
                                t_end=t_end,
                                lat_idx=p.lat_idx,
                                lon_idx=p.lon_idx,
                                dt_hours=p.dt_hours,
                                speed_kt=p.speed_kt,
                                heading_deg=p.heading_deg,
                            )
                        )
                        pieces_generated += 1

        print(
            f"  {basin_name.title()}: {fixes_recorded:,} eligible intensity fixes, "
            f"{segments_clipped:,} valid motion segments -> {pieces_generated:,} in-domain cell pieces."
        )

    # 3. Define Windows and Decades
    print("\n--- 3. Defining Windows and Analysis Periods ---")
    windows: Dict[str, Dict[str, Any]] = dict(BASELINE_WINDOWS)

    if include_decades:
        # Atlantic decades from 1850s to 2020s
        for dec in range(1850, 2030, 10):
            dec_label = f"{dec}s"
            windows[dec_label] = {
                "start_year": dec,
                "end_year": min(2025, dec + 9),
                "label": f"Calendar Decade {dec}s",
            }

    print(f"Total Windows to Compute: {len(windows)} per basin")

    # 4. Aggregation across Basin × Window × Grid Cell
    print("\n--- 4. Computing Intensity and Motion Grids ---")
    arrays_dict: Dict[str, np.ndarray] = {}

    for basin_name in ("atlantic", "pacific"):
        b_cov_start = basins_data[basin_name]["cov_start"]
        b_cov_end = basins_data[basin_name]["cov_end"]

        fixes = basin_fixes[basin_name]
        pieces = basin_pieces[basin_name]

        for win_name, win_meta in windows.items():
            req_start = win_meta["start_year"]
            req_end = win_meta["end_year"]

            # Pacific coverage begins in 1949: pre-coverage windows are unavailable
            if basin_name == "pacific" and req_end < b_cov_start:
                # Do not precompute pre-coverage Pacific decades
                continue

            eff_start = max(b_cov_start, req_start)
            eff_end = min(b_cov_end, req_end)

            prefix = f"{basin_name}__{win_name}__"

            # Date boundaries (UTC)
            win_start_dt = datetime(eff_start, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
            win_end_dt = datetime(eff_end, 12, 31, 23, 59, 59, 999999, tzinfo=timezone.utc)

            # --- A. Intensity Aggregation ---
            # Group fixes by (lat_idx, lon_idx) -> storm_id -> max(wind_kt)
            cell_storm_winds: Dict[Tuple[int, int], Dict[str, float]] = {}
            for f in fixes:
                if win_start_dt <= f.timestamp <= win_end_dt:
                    c_key = (f.lat_idx, f.lon_idx)
                    storm_dict = cell_storm_winds.setdefault(c_key, {})
                    if f.storm_id not in storm_dict or f.wind_kt > storm_dict[f.storm_id]:
                        storm_dict[f.storm_id] = f.wind_kt

            # Intensity arrays
            intensity_storm_count = np.zeros(GRID_SHAPE, dtype=np.int32)
            intensity_counts = np.zeros((*GRID_SHAPE, 7), dtype=np.int32)
            intensity_pmf = np.full((*GRID_SHAPE, 7), np.nan, dtype=np.float32)
            intensity_exceedance = np.full((*GRID_SHAPE, 7), np.nan, dtype=np.float32)
            intensity_mean_score = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            intensity_mean_peak_wind = np.full(GRID_SHAPE, np.nan, dtype=np.float32)

            for (lat_i, lon_i), s_winds in cell_storm_winds.items():
                peak_list = list(s_winds.values())
                (
                    st_cnt,
                    counts_d,
                    pmf_d,
                    exceed_d,
                    score,
                    mean_w,
                ) = compute_intensity_stats(peak_list)

                intensity_storm_count[lat_i, lon_i] = st_cnt
                for c_idx, cat in enumerate(CATEGORIES):
                    intensity_counts[lat_i, lon_i, c_idx] = counts_d[cat]
                    if pmf_d[cat] is not None:
                        intensity_pmf[lat_i, lon_i, c_idx] = pmf_d[cat]
                    if exceed_d[cat] is not None:
                        intensity_exceedance[lat_i, lon_i, c_idx] = exceed_d[cat]
                if score is not None:
                    intensity_mean_score[lat_i, lon_i] = score
                if mean_w is not None:
                    intensity_mean_peak_wind[lat_i, lon_i] = mean_w

            arrays_dict[f"{prefix}intensity_storm_count"] = intensity_storm_count
            arrays_dict[f"{prefix}intensity_counts"] = intensity_counts
            arrays_dict[f"{prefix}intensity_pmf"] = intensity_pmf
            arrays_dict[f"{prefix}intensity_exceedance"] = intensity_exceedance
            arrays_dict[f"{prefix}intensity_mean_score"] = intensity_mean_score
            arrays_dict[f"{prefix}intensity_mean_peak_wind"] = intensity_mean_peak_wind

            # --- B. Motion Aggregation ---
            # Group segment pieces by (lat_idx, lon_idx)
            cell_pieces: Dict[Tuple[int, int], List[SegmentPieceRecord]] = {}
            for p in pieces:
                if p.t_end >= win_start_dt and p.t_start <= win_end_dt:
                    # Clip duration at window boundaries if needed
                    t_a = max(p.t_start, win_start_dt)
                    t_b = min(p.t_end, win_end_dt)
                    eff_dt = (t_b - t_a).total_seconds() / 3600.0
                    if eff_dt > 0:
                        c_key = (p.lat_idx, p.lon_idx)
                        p_eff = SegmentPieceRecord(
                            storm_id=p.storm_id,
                            t_start=t_a,
                            t_end=t_b,
                            lat_idx=p.lat_idx,
                            lon_idx=p.lon_idx,
                            dt_hours=eff_dt,
                            speed_kt=p.speed_kt,
                            heading_deg=p.heading_deg,
                        )
                        cell_pieces.setdefault(c_key, []).append(p_eff)

            # Speed arrays
            speed_distinct_storms = np.zeros(GRID_SHAPE, dtype=np.int32)
            speed_segment_count = np.zeros(GRID_SHAPE, dtype=np.int32)
            speed_storm_hours = np.zeros(GRID_SHAPE, dtype=np.float32)
            speed_mean_kt = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            speed_q25_kt = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            speed_median_kt = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            speed_q75_kt = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            speed_iqr_kt = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            speed_histogram_hours = np.zeros((*GRID_SHAPE, 13), dtype=np.float32)
            speed_histogram_pmf = np.full((*GRID_SHAPE, 13), np.nan, dtype=np.float32)

            # Heading arrays
            heading_storm_hours = np.zeros(GRID_SHAPE, dtype=np.float32)
            heading_segment_count = np.zeros(GRID_SHAPE, dtype=np.int32)
            heading_mean_deg = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            heading_resultant_length = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            heading_arc50_start_deg = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            heading_arc50_width_deg = np.full(GRID_SHAPE, np.nan, dtype=np.float32)
            heading_histogram_hours = np.zeros((*GRID_SHAPE, 8), dtype=np.float32)
            heading_histogram_pmf = np.full((*GRID_SHAPE, 8), np.nan, dtype=np.float32)

            for (lat_i, lon_i), p_list in cell_pieces.items():
                distinct_storms = len({p.storm_id for p in p_list})
                seg_count = len(p_list)
                speeds = [p.speed_kt for p in p_list]
                weights = [p.dt_hours for p in p_list]
                tot_hours = sum(weights)

                speed_distinct_storms[lat_i, lon_i] = distinct_storms
                speed_segment_count[lat_i, lon_i] = seg_count
                speed_storm_hours[lat_i, lon_i] = tot_hours

                if tot_hours > 0:
                    mean_s, q25, med, q75, iqr = compute_speed_quantiles(speeds, weights)
                    if mean_s is not None:
                        speed_mean_kt[lat_i, lon_i] = mean_s
                        speed_q25_kt[lat_i, lon_i] = q25
                        speed_median_kt[lat_i, lon_i] = med
                        speed_q75_kt[lat_i, lon_i] = q75
                        speed_iqr_kt[lat_i, lon_i] = iqr

                    spd_hist_h, spd_hist_p = compute_speed_histogram(speeds, weights)
                    for b_i, b_name in enumerate(SPEED_BINS):
                        speed_histogram_hours[lat_i, lon_i, b_i] = spd_hist_h[b_name]
                        if spd_hist_p[b_name] is not None:
                            speed_histogram_pmf[lat_i, lon_i, b_i] = spd_hist_p[b_name]

                # Valid headings (exclude stationary pieces where heading is None)
                hdg_pieces = [p for p in p_list if p.heading_deg is not None]
                if hdg_pieces:
                    hdg_angles = [p.heading_deg for p in hdg_pieces]
                    hdg_weights = [p.dt_hours for p in hdg_pieces]
                    hdg_tot_hours = sum(hdg_weights)

                    heading_storm_hours[lat_i, lon_i] = hdg_tot_hours
                    heading_segment_count[lat_i, lon_i] = len(hdg_pieces)

                    mean_deg, r_len = compute_circular_mean_and_length(hdg_angles, hdg_weights)
                    if mean_deg is not None:
                        heading_mean_deg[lat_i, lon_i] = mean_deg
                    if r_len is not None:
                        heading_resultant_length[lat_i, lon_i] = r_len

                    arc50 = compute_shortest_50_arc(hdg_angles, hdg_weights)
                    if arc50 is not None:
                        heading_arc50_start_deg[lat_i, lon_i] = arc50[0]
                        heading_arc50_width_deg[lat_i, lon_i] = arc50[1]

                    cmp_h, cmp_p = compute_compass_histogram(hdg_angles, hdg_weights)
                    for s_i, s_name in enumerate(COMPASS_SECTORS):
                        heading_histogram_hours[lat_i, lon_i, s_i] = cmp_h[s_name]
                        if cmp_p[s_name] is not None:
                            heading_histogram_pmf[lat_i, lon_i, s_i] = cmp_p[s_name]

            arrays_dict[f"{prefix}speed_distinct_storms"] = speed_distinct_storms
            arrays_dict[f"{prefix}speed_segment_count"] = speed_segment_count
            arrays_dict[f"{prefix}speed_storm_hours"] = speed_storm_hours
            arrays_dict[f"{prefix}speed_mean_kt"] = speed_mean_kt
            arrays_dict[f"{prefix}speed_q25_kt"] = speed_q25_kt
            arrays_dict[f"{prefix}speed_median_kt"] = speed_median_kt
            arrays_dict[f"{prefix}speed_q75_kt"] = speed_q75_kt
            arrays_dict[f"{prefix}speed_iqr_kt"] = speed_iqr_kt
            arrays_dict[f"{prefix}speed_histogram_hours"] = speed_histogram_hours
            arrays_dict[f"{prefix}speed_histogram_pmf"] = speed_histogram_pmf

            arrays_dict[f"{prefix}heading_storm_hours"] = heading_storm_hours
            arrays_dict[f"{prefix}heading_segment_count"] = heading_segment_count
            arrays_dict[f"{prefix}heading_mean_deg"] = heading_mean_deg
            arrays_dict[f"{prefix}heading_resultant_length"] = heading_resultant_length
            arrays_dict[f"{prefix}heading_arc50_start_deg"] = heading_arc50_start_deg
            arrays_dict[f"{prefix}heading_arc50_width_deg"] = heading_arc50_width_deg
            arrays_dict[f"{prefix}heading_histogram_hours"] = heading_histogram_hours
            arrays_dict[f"{prefix}heading_histogram_pmf"] = heading_histogram_pmf

    # 5. Save Artifacts
    print("\n--- 5. Saving Artifacts ---")
    npz_path = os.path.join(output_dir, "climatology_v1.npz")
    manifest_path = os.path.join(output_dir, "climatology_manifest_v1.json")
    audit_sample_path = os.path.join(output_dir, "climatology_audit_sample_v1.csv")

    # Atomic write to temporary file first
    temp_npz = os.path.join(output_dir, "climatology_v1_tmp.npz")
    np.savez_compressed(temp_npz, **arrays_dict)
    os.replace(temp_npz, npz_path)

    npz_size = os.path.getsize(npz_path)
    npz_sha = compute_sha256(npz_path)
    print(f"NumPy Artifact: {npz_path} ({npz_size:,} bytes | SHA-256: {npz_sha})")

    # Manifest
    elapsed_build = time.perf_counter() - t0
    peak_mem = get_peak_memory_mb()

    manifest_content = {
        "dataset_name": "North American Tropical Cyclone Climatology",
        "version": "1.0.0",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "build_duration_seconds": round(elapsed_build, 2),
        "peak_memory_mb": round(peak_mem, 1),
        "grid": {
            "latitude_min": DOMAIN_LAT_MIN,
            "latitude_max": DOMAIN_LAT_MAX,
            "longitude_min": DOMAIN_LON_MIN,
            "longitude_max": DOMAIN_LON_MAX,
            "cell_size_deg": 1.0,
            "lat_cells": GRID_SHAPE[0],
            "lon_cells": GRID_SHAPE[1],
            "total_cells": GRID_SHAPE[0] * GRID_SHAPE[1],
            "convention": "lower_inclusive_upper_exclusive",
        },
        "basins": {
            "atlantic": {
                "coverage_start": 1851,
                "coverage_end": 2025,
                "source_file": os.path.basename(atlantic_path),
                "source_sha256": atl_sha,
                "total_storms": len(storms_atl),
                "total_fixes": len(obs_atl),
                "eligible_fixes": audit_atl.eligible_tropical_fixes,
                "excluded_fixes": audit_atl.excluded_non_tropical_fixes,
                "excluded_breakdown": audit_atl.excluded_by_status,
                "wind_status_inconsistencies": len(audit_atl.wind_status_inconsistencies),
            },
            "pacific": {
                "coverage_start": 1949,
                "coverage_end": 2025,
                "source_file": os.path.basename(pacific_path),
                "source_sha256": pac_sha,
                "total_storms": len(storms_pac),
                "total_fixes": len(obs_pac),
                "eligible_fixes": audit_pac.eligible_tropical_fixes,
                "excluded_fixes": audit_pac.excluded_non_tropical_fixes,
                "excluded_breakdown": audit_pac.excluded_by_status,
                "wind_status_inconsistencies": len(audit_pac.wind_status_inconsistencies),
            },
        },
        "windows": windows,
        "era_labels": ERA_LABELS,
        "categories": list(CATEGORIES),
        "speed_bins": list(SPEED_BINS),
        "compass_sectors": list(COMPASS_SECTORS),
    }

    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_content, f, indent=2)
    print(f"Manifest JSON:  {manifest_path}")

    # Generate Spot-Check Audit CSV
    print("\n--- 6. Generating Spot-Check Audit Sample CSV ---")
    sample_queries = [
        {"name": "New Orleans offshore", "lat": 27.5, "lon": -90.5, "basin": "atlantic", "window": "since_1966"},
        {"name": "New Orleans (all)", "lat": 27.5, "lon": -90.5, "basin": "atlantic", "window": "since_1851"},
        {"name": "Miami / S. Florida", "lat": 25.5, "lon": -80.5, "basin": "atlantic", "window": "since_1944"},
        {"name": "Outer Banks NC", "lat": 35.5, "lon": -75.5, "basin": "atlantic", "window": "since_1966"},
        {"name": "Cabo San Lucas (Baja)", "lat": 22.5, "lon": -109.5, "basin": "pacific", "window": "since_1966"},
        {"name": "Acapulco (Otis region)", "lat": 16.5, "lon": -99.5, "basin": "pacific", "window": "since_1966"},
        {"name": "Acapulco (1851 start)", "lat": 16.5, "lon": -99.5, "basin": "pacific", "window": "since_1851"},
        {"name": "Acapulco (1944 start)", "lat": 16.5, "lon": -99.5, "basin": "pacific", "window": "since_1944"},
        {"name": "Central Pacific Hawaii", "lat": 19.5, "lon": -155.5, "basin": "pacific", "window": "since_1966"},
        {"name": "Mid-Atlantic Empty Cell", "lat": 65.5, "lon": -35.5, "basin": "atlantic", "window": "since_1966"},
    ]

    sample_rows = []
    # Temporary test query directly from generated arrays
    for sq in sample_queries:
        lat = sq["lat"]
        lon = sq["lon"]
        b = sq["basin"]
        w = sq["window"]
        lat_idx = int(math.floor(lat))
        lon_idx = int(math.floor(lon)) - DOMAIN_LON_MIN

        pref = f"{b}__{w}__"
        st_count = int(arrays_dict[f"{pref}intensity_storm_count"][lat_idx, lon_idx]) if f"{pref}intensity_storm_count" in arrays_dict else 0
        c3_exceed = float(arrays_dict[f"{pref}intensity_exceedance"][lat_idx, lon_idx, 4]) if (f"{pref}intensity_exceedance" in arrays_dict and st_count > 0) else None
        spd_mean = float(arrays_dict[f"{pref}speed_mean_kt"][lat_idx, lon_idx]) if f"{pref}speed_mean_kt" in arrays_dict else None
        q25 = float(arrays_dict[f"{pref}speed_q25_kt"][lat_idx, lon_idx]) if f"{pref}speed_q25_kt" in arrays_dict else None
        q75 = float(arrays_dict[f"{pref}speed_q75_kt"][lat_idx, lon_idx]) if f"{pref}speed_q75_kt" in arrays_dict else None
        hdg_mean = float(arrays_dict[f"{pref}heading_mean_deg"][lat_idx, lon_idx]) if f"{pref}heading_mean_deg" in arrays_dict else None
        arc_s = float(arrays_dict[f"{pref}heading_arc50_start_deg"][lat_idx, lon_idx]) if f"{pref}heading_arc50_start_deg" in arrays_dict else None
        arc_w = float(arrays_dict[f"{pref}heading_arc50_width_deg"][lat_idx, lon_idx]) if f"{pref}heading_arc50_width_deg" in arrays_dict else None

        sample_rows.append({
            "query_name": sq["name"],
            "lat": lat,
            "lon": lon,
            "basin": b,
            "window": w,
            "storm_count": st_count,
            "exceedance_C3": round(c3_exceed, 4) if c3_exceed is not None else "null",
            "speed_mean_kt": round(spd_mean, 2) if (spd_mean is not None and not math.isnan(spd_mean)) else "null",
            "speed_q25_kt": round(q25, 2) if (q25 is not None and not math.isnan(q25)) else "null",
            "speed_q75_kt": round(q75, 2) if (q75 is not None and not math.isnan(q75)) else "null",
            "heading_mean_deg": round(hdg_mean, 1) if (hdg_mean is not None and not math.isnan(hdg_mean)) else "null",
            "arc50_start_deg": round(arc_s, 1) if (arc_s is not None and not math.isnan(arc_s)) else "null",
            "arc50_width_deg": round(arc_w, 1) if (arc_w is not None and not math.isnan(arc_w)) else "null",
        })

    pd.DataFrame(sample_rows).to_csv(audit_sample_path, index=False)
    print(f"Audit Sample CSV: {audit_sample_path}")

    print("\n" + "=" * 75)
    print(f"Build Complete in {elapsed_build:.2f} seconds! Peak Memory: {peak_mem:.1f} MB")
    print("=" * 75)

    return npz_path, manifest_path, audit_sample_path


def main():
    default_atl = "Storm_Data/raw/hurdat2/hurdat2-1851-2025-092326.txt"
    default_pac = "Storm_Data/raw/hurdat2/hurdat2-nepac-1949-2025-092926.txt"

    parser = argparse.ArgumentParser(description="Build Tropical Cyclone Climatology Artifacts.")
    parser.add_argument("--atlantic", default=default_atl, help=f"Atlantic HURDAT2 raw file (default: {default_atl})")
    parser.add_argument("--pacific", default=default_pac, help=f"Pacific HURDAT2 raw file (default: {default_pac})")
    parser.add_argument("--output-dir", default="Storm_Data/final", help="Target artifact output directory")
    args = parser.parse_args()

    build_climatology(
        atlantic_path=args.atlantic,
        pacific_path=args.pacific,
        output_dir=args.output_dir,
    )


if __name__ == "__main__":
    main()
