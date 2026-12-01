#!/usr/bin/env python3
"""
HURDAT2 Standardization Pipeline for North Atlantic Climatology

Parses NOAA National Hurricane Center's Atlantic Hurricane Database (HURDAT2)
into two standardized, optimized Parquet datasets:
1. data/processed/north_atlantic/hurdat2/storms.parquet
2. data/processed/north_atlantic/hurdat2/observations.parquet

Preserves NOAA's original measurement conventions:
- Wind speed in knots (kt)
- Central pressure in millibars (mb)
- Wind radii in nautical miles (nm)
- Timestamps in UTC
- Missing values as null (never zero)
"""

import argparse
import hashlib
import os
import sys
import numpy as np
import pandas as pd


def compute_sha256(filepath: str) -> str:
    """Compute SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def parse_hurdat2_raw(filepath: str):
    """
    Parse raw HURDAT2 ASCII format text file into storm metadata and observation lists.
    Extracts all 21 columns per observation fix and all storm header fields.
    """
    print(f"Reading raw HURDAT2 ASCII file: {filepath}...")
    storms = []
    observations = []

    with open(filepath, "r", encoding="utf-8") as f:
        current_storm = None
        expected_obs = 0
        actual_obs = 0

        for line in f:
            line = line.strip()
            if not line:
                continue
            parts = [p.strip() for p in line.split(",")]

            # Header line: e.g. AL092021, IDA, 40,
            if len(parts) >= 3 and parts[0].startswith("AL") and len(parts[0]) == 8:
                if current_storm is not None:
                    assert actual_obs == expected_obs, (
                        f"Observation count mismatch for {current_storm['storm_id']}: "
                        f"header stated {expected_obs}, parsed {actual_obs}"
                    )
                storm_id = parts[0]
                name = parts[1]
                expected_obs = int(parts[2])
                season = int(storm_id[4:8])

                current_storm = {
                    "storm_id": storm_id,
                    "name": name,
                    "season": season,
                    "observation_count": expected_obs,
                }
                storms.append(current_storm)
                actual_obs = 0
            else:
                # Observation line (21 columns)
                actual_obs += 1
                date_str = parts[0]
                time_str = parts[1]
                rec_id = parts[2] if parts[2] else None
                status = parts[3]

                # Latitude and Longitude parsing to signed decimal degrees
                lat_raw = parts[4]
                lon_raw = parts[5]
                lat = float(lat_raw[:-1]) * (-1.0 if lat_raw[-1].upper() == "S" else 1.0)
                lon = float(lon_raw[:-1]) * (-1.0 if lon_raw[-1].upper() == "W" else 1.0)

                # Wind speed (kt): -99 is missing -> null
                wind_raw = int(parts[6])
                wind_kt = float(wind_raw) if wind_raw >= 0 else np.nan

                # Minimum central pressure (mb): -999 is missing -> null
                pres_raw = int(parts[7])
                pressure_mb = float(pres_raw) if pres_raw > 0 else np.nan

                # 34-knot wind radii (nm): -999 is missing -> null, 0 is valid 0 nm extent
                r34_ne = float(parts[8]) if int(parts[8]) >= 0 else np.nan
                r34_se = float(parts[9]) if int(parts[9]) >= 0 else np.nan
                r34_sw = float(parts[10]) if int(parts[10]) >= 0 else np.nan
                r34_nw = float(parts[11]) if int(parts[11]) >= 0 else np.nan

                # 50-knot wind radii (nm): -999 is missing -> null
                r50_ne = float(parts[12]) if int(parts[12]) >= 0 else np.nan
                r50_se = float(parts[13]) if int(parts[13]) >= 0 else np.nan
                r50_sw = float(parts[14]) if int(parts[14]) >= 0 else np.nan
                r50_nw = float(parts[15]) if int(parts[15]) >= 0 else np.nan

                # 64-knot wind radii (nm): -999 is missing -> null
                r64_ne = float(parts[16]) if int(parts[16]) >= 0 else np.nan
                r64_se = float(parts[17]) if int(parts[17]) >= 0 else np.nan
                r64_sw = float(parts[18]) if int(parts[18]) >= 0 else np.nan
                r64_nw = float(parts[19]) if int(parts[19]) >= 0 else np.nan

                # Radius of maximum wind (nm): -999 is missing -> null
                rmw_nm = float(parts[20]) if int(parts[20]) >= 0 else np.nan

                observations.append({
                    "storm_id": current_storm["storm_id"],
                    "date": date_str,
                    "time": time_str,
                    "record_identifier": rec_id,
                    "status": status,
                    "latitude": np.float32(lat),
                    "longitude": np.float32(lon),
                    "wind_kt": np.float32(wind_kt),
                    "pressure_mb": np.float32(pressure_mb),
                    "r34_ne_nm": np.float32(r34_ne),
                    "r34_se_nm": np.float32(r34_se),
                    "r34_sw_nm": np.float32(r34_sw),
                    "r34_nw_nm": np.float32(r34_nw),
                    "r50_ne_nm": np.float32(r50_ne),
                    "r50_se_nm": np.float32(r50_se),
                    "r50_sw_nm": np.float32(r50_sw),
                    "r50_nw_nm": np.float32(r50_nw),
                    "r64_ne_nm": np.float32(r64_ne),
                    "r64_se_nm": np.float32(r64_se),
                    "r64_sw_nm": np.float32(r64_sw),
                    "r64_nw_nm": np.float32(r64_nw),
                    "rmw_nm": np.float32(rmw_nm),
                })

        if current_storm is not None:
            assert actual_obs == expected_obs, (
                f"Observation count mismatch for final storm {current_storm['storm_id']}: "
                f"header stated {expected_obs}, parsed {actual_obs}"
            )

    print(f"Parsed {len(storms):,} storms and {len(observations):,} observations.")
    return storms, observations


def build_hurdat2_datasets(raw_path: str, output_dir: str):
    """
    Parse raw HURDAT2 file, build storms and observations DataFrames,
    and save them as optimized Parquet files.
    """
    storms_raw, obs_raw = parse_hurdat2_raw(raw_path)

    # 1. Observations DataFrame
    obs_df = pd.DataFrame(obs_raw)
    obs_df["timestamp"] = pd.to_datetime(
        obs_df["date"] + obs_df["time"],
        format="%Y%m%d%H%M",
        utc=True,
    )

    # Order columns logically
    obs_cols = [
        "storm_id",
        "timestamp",
        "date",
        "time",
        "record_identifier",
        "status",
        "latitude",
        "longitude",
        "wind_kt",
        "pressure_mb",
        "r34_ne_nm",
        "r34_se_nm",
        "r34_sw_nm",
        "r34_nw_nm",
        "r50_ne_nm",
        "r50_se_nm",
        "r50_sw_nm",
        "r50_nw_nm",
        "r64_ne_nm",
        "r64_se_nm",
        "r64_sw_nm",
        "r64_nw_nm",
        "rmw_nm",
    ]
    obs_df = obs_df[obs_cols]

    # Explicit string typing for identifiers
    obs_df["storm_id"] = obs_df["storm_id"].astype("string")
    obs_df["date"] = obs_df["date"].astype("string")
    obs_df["time"] = obs_df["time"].astype("string")
    obs_df["record_identifier"] = obs_df["record_identifier"].astype("string")
    obs_df["status"] = obs_df["status"].astype("string")

    # 2. Storms DataFrame
    storms_df = pd.DataFrame(storms_raw)
    storms_df["storm_id"] = storms_df["storm_id"].astype("string")
    storms_df["name"] = storms_df["name"].astype("string")
    storms_df["season"] = storms_df["season"].astype("int32")
    storms_df["observation_count"] = storms_df["observation_count"].astype("int32")

    # Aggregate storm-level metrics from observation records
    # Note: max_wind_kt calculated ONLY from valid wind measurements (wind_kt >= 0)
    storm_metrics = obs_df.groupby("storm_id").agg(
        first_obs_time=("timestamp", "min"),
        last_obs_time=("timestamp", "max"),
        max_wind_kt=("wind_kt", "max"),
        min_pressure_mb=("pressure_mb", "min"),
        calculated_count=("timestamp", "count"),
    ).reset_index()

    storms_df = pd.merge(storms_df, storm_metrics, on="storm_id", how="left")

    # Verify counts
    assert (storms_df["observation_count"] == storms_df["calculated_count"]).all(), (
        "Calculated observation count does not match header observation count!"
    )
    storms_df = storms_df.drop(columns=["calculated_count"])

    # Ensure max_wind_kt and min_pressure_mb are float32
    storms_df["max_wind_kt"] = storms_df["max_wind_kt"].astype(np.float32)
    storms_df["min_pressure_mb"] = storms_df["min_pressure_mb"].astype(np.float32)

    # 3. Save Parquet Datasets
    os.makedirs(output_dir, exist_ok=True)
    storms_path = os.path.join(output_dir, "storms.parquet")
    obs_path = os.path.join(output_dir, "observations.parquet")

    print(f"\nWriting {storms_path}...")
    storms_df.to_parquet(storms_path, index=False, compression="zstd")
    storms_size = os.path.getsize(storms_path)
    storms_sha = compute_sha256(storms_path)
    print(f"  Saved: {storms_size:,} bytes | SHA-256: {storms_sha}")

    print(f"\nWriting {obs_path}...")
    obs_df.to_parquet(obs_path, index=False, compression="zstd")
    obs_size = os.path.getsize(obs_path)
    obs_sha = compute_sha256(obs_path)
    print(f"  Saved: {obs_size:,} bytes | SHA-256: {obs_sha}")

    # Summary
    print("\n=== HURDAT2 Standardization Summary ===")
    print(f"Total Unique Storms:       {len(storms_df):,}")
    print(f"Total Observations:        {len(obs_df):,}")
    print(f"Seasons Covered:           {storms_df['season'].min()} – {storms_df['season'].max()} ({storms_df['season'].nunique()} seasons)")
    print(f"Temporal Range:            {obs_df['timestamp'].min()} to {obs_df['timestamp'].max()}")
    print(f"Missing Wind Fixes (null): {obs_df['wind_kt'].isna().sum():,} ({obs_df['wind_kt'].isna().mean()*100:.2f}%)")
    print(f"Missing Pressure Fixes:    {obs_df['pressure_mb'].isna().sum():,} ({obs_df['pressure_mb'].isna().mean()*100:.2f}%)")
    print(f"Storms with Valid Max Wind:{storms_df['max_wind_kt'].notna().sum():,} of {len(storms_df):,}")

    return storms_df, obs_df


def main():
    parser = argparse.ArgumentParser(description="Standardize raw HURDAT2 into clean Parquet tables.")
    parser.add_argument(
        "--input",
        default="data/raw/hurdat2/hurdat2-1851-2025-092326.txt",
        help="Path to raw HURDAT2 ASCII file",
    )
    parser.add_argument(
        "--output-dir",
        default="data/processed/north_atlantic/hurdat2",
        help="Output directory for storms.parquet and observations.parquet",
    )
    args = parser.parse_args()

    build_hurdat2_datasets(raw_path=args.input, output_dir=args.output_dir)


if __name__ == "__main__":
    main()
