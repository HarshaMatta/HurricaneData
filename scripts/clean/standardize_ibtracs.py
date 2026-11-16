#!/usr/bin/env python3
"""
IBTrACS Standardization Pipeline
Transforms raw IBTrACS data into optimized, analysis-ready Parquet tables:
1. data/processed/observations/ibtracs_observations.parquet (306,541 rows)
2. data/processed/storms/ibtracs_storms.parquet (4,922 rows)
"""

import argparse
import json
import os
import sys
import numpy as np
import pandas as pd

# Custom NA values to prevent 'NA' (North Atlantic) from being converted to NaN
IBTRACS_NA_VALUES = ["", " ", "  ", "   ", "    ", "     ", "nan", "NaN", "null", "NULL"]


def load_raw_ibtracs(csv_path: str, units_json_path: str, cutoff_date: str = "2025-12-31 23:59:59"):
    """Load raw IBTrACS CSV, drop units row, filter to 1980-2025 window, and apply clean types."""
    print(f"Loading raw CSV from {csv_path}...")
    df = pd.read_csv(
        csv_path,
        skiprows=[1],
        keep_default_na=False,
        na_values=IBTRACS_NA_VALUES,
        low_memory=False,
    )
    print(f"Loaded raw records: {df.shape[0]:,} rows x {df.shape[1]:,} columns")

    # Time parsing and filtering
    iso_time_parsed = pd.to_datetime(df["ISO_TIME"], errors="coerce", utc=True)
    cutoff_dt = pd.to_datetime(cutoff_date, utc=True)
    in_scope_mask = iso_time_parsed <= cutoff_dt

    df_scope = df[in_scope_mask].copy()
    df_scope["ISO_TIME_UTC"] = iso_time_parsed[in_scope_mask]

    print(f"Filtered to target analysis window (<= {cutoff_date}): {df_scope.shape[0]:,} rows")

    # Load units to determine numeric columns
    numeric_units = {"kts", "mb", "km", "nmile", "degrees_north", "degrees_east", "degrees", "ft", "second", "1"}
    units = {}
    if os.path.exists(units_json_path):
        with open(units_json_path, "r", encoding="utf-8") as f:
            units = json.load(f)

    # Cast numeric columns to float32
    for col in df_scope.columns:
        if col in ["ISO_TIME", "ISO_TIME_UTC"]:
            continue
        unit = units.get(col, "")
        if unit in numeric_units or col.endswith(("_WIND", "_PRES", "_LAT", "_LON", "_RMW", "_EYE", "_POCI", "_ROCI", "_SPEED", "_DIR")):
            df_scope[col] = pd.to_numeric(df_scope[col], errors="coerce").astype("float32")

    return df_scope


def build_observations_table(df_scope: pd.DataFrame, output_path: str):
    """Build and save observation-level Parquet dataset with lowercase snake_case column names."""
    print("\n--- Generating Observation-Level Parquet Table ---")
    obs_df = df_scope.copy()

    # Standardize column names to lowercase snake_case
    obs_df["iso_time"] = obs_df["ISO_TIME_UTC"]
    obs_df = obs_df.drop(columns=["ISO_TIME_UTC", "ISO_TIME"])
    
    # Rename all columns to lowercase
    obs_df.columns = [col.lower() for col in obs_df.columns]

    # Reorder primary identification columns to the front
    primary_front_cols = [
        "sid", "season", "name", "iso_time", "basin", "subbasin", "nature",
        "lat", "lon", "track_type", "dist2land", "landfall",
        "wmo_wind", "wmo_pres", "wmo_agency",
        "usa_agency", "usa_atcf_id", "usa_status", "usa_wind", "usa_pres", "usa_sshs",
        "usa_r34_ne", "usa_r34_se", "usa_r34_sw", "usa_r34_nw",
        "usa_r50_ne", "usa_r50_se", "usa_r50_sw", "usa_r50_nw",
        "usa_r64_ne", "usa_r64_se", "usa_r64_sw", "usa_r64_nw",
        "usa_rmw", "usa_eye", "usa_poci", "usa_roci",
        "storm_speed", "storm_dir"
    ]
    
    remaining_cols = [c for c in obs_df.columns if c not in primary_front_cols]
    final_cols = [c for c in primary_front_cols if c in obs_df.columns] + remaining_cols
    obs_df = obs_df[final_cols]

    # Sort deterministically by SID and iso_time
    obs_df = obs_df.sort_values(["sid", "iso_time"]).reset_index(drop=True)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    obs_df.to_parquet(output_path, compression="zstd", index=False)

    file_size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"Saved observations table to: {output_path}")
    print(f"Shape: {obs_df.shape[0]:,} rows x {obs_df.shape[1]:,} columns | Size: {file_size_mb:.2f} MB")

    return obs_df


def build_storms_table(df_scope: pd.DataFrame, output_path: str):
    """Build and save storm metadata Parquet dataset with one row per unique SID."""
    print("\n--- Generating Storm Metadata Parquet Table ---")
    
    # Multi-agency wind and pressure columns for composite intensity
    wind_cols = [c for c in ["WMO_WIND", "USA_WIND", "TOKYO_WIND", "CMA_WIND", "HKO_WIND", "BOM_WIND", "REUNION_WIND", "NEWDELHI_WIND"] if c in df_scope.columns]
    pres_cols = [c for c in ["WMO_PRES", "USA_PRES", "TOKYO_PRES", "CMA_PRES", "HKO_PRES", "BOM_PRES", "REUNION_PRES", "NEWDELHI_PRES"] if c in df_scope.columns]

    df_scope["MAX_WIND_ROW"] = df_scope[wind_cols].max(axis=1)
    df_scope["MIN_PRES_ROW"] = df_scope[pres_cols].min(axis=1)

    # Fast vectorized aggregation per storm
    def canonical_name(names):
        valid = [n for n in names if pd.notna(n) and n not in ["UNNAMED", "NOT_NAMED", ""]]
        return valid[0] if valid else (names.iloc[0] if len(names) > 0 and pd.notna(names.iloc[0]) else "UNNAMED")

    def basin_sequence(basins):
        clean_basins = list(dict.fromkeys([b for b in basins if pd.notna(b) and b != ""]))
        return ",".join(clean_basins)

    base = df_scope.groupby("SID", sort=False).agg(
        season=("SEASON", "first"),
        name=("NAME", canonical_name),
        num_obs=("ISO_TIME_UTC", "count"),
        start_time=("ISO_TIME_UTC", "min"),
        end_time=("ISO_TIME_UTC", "max"),
        genesis_basin=("BASIN", lambda b: b.dropna().iloc[0] if len(b.dropna()) > 0 else "UNKNOWN"),
        basins_traversed=("BASIN", basin_sequence),
        num_basins=("BASIN", lambda b: b.nunique()),
        max_wmo_wind=("WMO_WIND", "max"),
        min_wmo_pres=("WMO_PRES", "min"),
        max_usa_wind=("USA_WIND", "max"),
        min_usa_pres=("USA_PRES", "min"),
        max_usa_sshs=("USA_SSHS", "max"),
        max_wind_any=("MAX_WIND_ROW", "max"),
        min_pres_any=("MIN_PRES_ROW", "min"),
    ).reset_index()

    base.columns = [c.lower() for c in base.columns]
    base["duration_hours"] = ((base["end_time"] - base["start_time"]).dt.total_seconds() / 3600.0).astype("float32")
    base["season"] = base["season"].astype("int16")
    base["num_obs"] = base["num_obs"].astype("int32")
    base["num_basins"] = base["num_basins"].astype("int16")

    # Order columns cleanly
    storm_cols = [
        "sid", "season", "name", "num_obs", "start_time", "end_time", "duration_hours",
        "genesis_basin", "basins_traversed", "num_basins",
        "max_wmo_wind", "min_wmo_pres",
        "max_usa_wind", "min_usa_pres", "max_usa_sshs",
        "max_wind_any", "min_pres_any"
    ]
    storms_df = base[storm_cols].sort_values(["season", "start_time", "sid"]).reset_index(drop=True)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    storms_df.to_parquet(output_path, compression="zstd", index=False)

    file_size_kb = os.path.getsize(output_path) / 1024
    print(f"Saved storms table to: {output_path}")
    print(f"Shape: {storms_df.shape[0]:,} rows x {storms_df.shape[1]:,} columns | Size: {file_size_kb:.1f} KB")

    return storms_df


def main():
    parser = argparse.ArgumentParser(description="Standardize IBTrACS datasets into observation and storm Parquet files.")
    parser.add_argument(
        "--input",
        "-i",
        default="data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv",
        help="Path to raw IBTrACS CSV",
    )
    parser.add_argument(
        "--units",
        "-u",
        default="docs/ibtracs_column_units.json",
        help="Path to units JSON",
    )
    parser.add_argument(
        "--obs-out",
        "-o",
        default="data/processed/observations/ibtracs_observations.parquet",
        help="Output path for observations Parquet",
    )
    parser.add_argument(
        "--storms-out",
        "-s",
        default="data/processed/storms/ibtracs_storms.parquet",
        help="Output path for storms Parquet",
    )
    parser.add_argument(
        "--cutoff",
        "-c",
        default="2025-12-31 23:59:59",
        help="Cutoff timestamp for historical analysis",
    )
    args = parser.parse_args()

    df_scope = load_raw_ibtracs(args.input, args.units, cutoff_date=args.cutoff)
    build_observations_table(df_scope, args.obs_out)
    build_storms_table(df_scope, args.storms_out)
    print("\n[SUCCESS] IBTrACS standardization pipeline completed.")


if __name__ == "__main__":
    main()
