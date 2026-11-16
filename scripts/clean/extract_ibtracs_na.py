#!/usr/bin/env python3
"""
Extract North Atlantic (BASIN == 'NA') subset from IBTrACS Since-1980 dataset.
Preserves all 174 original columns, exact missing values, and saves under data/processed/ibtracs/.
"""

import argparse
import csv
import hashlib
import os
import sys
import pandas as pd

IBTRACS_NA_VALUES = ["", " ", "  ", "   ", "    ", "     ", "nan", "NaN", "null", "NULL"]


def compute_sha256(filepath: str) -> str:
    """Compute SHA-256 checksum."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def extract_north_atlantic_subset(
    raw_csv_path: str,
    output_csv_path: str,
    output_parquet_path: str = None,
):
    print(f"Reading raw IBTrACS CSV from: {raw_csv_path}...")

    # First, read the two header rows (column names and units)
    with open(raw_csv_path, "r", encoding="utf-8", errors="replace") as f:
        reader = csv.reader(f)
        header_row = next(reader)
        units_row = next(reader)

    print(f"Total columns in raw file: {len(header_row)}")

    # Load data with custom na_values so 'NA' is preserved as string
    df = pd.read_csv(
        raw_csv_path,
        skiprows=[1],
        keep_default_na=False,
        na_values=IBTRACS_NA_VALUES,
        low_memory=False,
    )
    print(f"Total global observations loaded: {len(df):,}")

    # Extract all rows where BASIN == 'NA'
    na_df = df[df["BASIN"] == "NA"].copy()
    print(f"Extracted North Atlantic observations (BASIN == 'NA'): {len(na_df):,}")
    print(f"Unique North Atlantic storms (SID): {na_df['SID'].nunique():,}")
    print(f"Date range: {na_df['ISO_TIME'].min()} to {na_df['ISO_TIME'].max()}")

    # Ensure output directory exists
    os.makedirs(os.path.dirname(output_csv_path), exist_ok=True)

    # Save CSV preserving the exact IBTrACS 2-row header (columns + units)
    print(f"\nWriting North Atlantic CSV to: {output_csv_path}...")
    with open(output_csv_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header_row)
        writer.writerow(units_row)

    # Append data rows
    na_df.to_csv(output_csv_path, mode="a", index=False, header=False)

    csv_size = os.path.getsize(output_csv_path)
    csv_sha = compute_sha256(output_csv_path)
    print(f"Saved CSV: {output_csv_path}")
    print(f"  Size: {csv_size:,} bytes ({csv_size / (1024*1024):.2f} MB)")
    print(f"  SHA-256: {csv_sha}")

    # Also save Parquet for high-performance downstream queries if requested
    if output_parquet_path:
        os.makedirs(os.path.dirname(output_parquet_path), exist_ok=True)
        na_df.to_parquet(output_parquet_path, compression="zstd", index=False)
        parq_size = os.path.getsize(output_parquet_path)
        parq_sha = compute_sha256(output_parquet_path)
        print(f"\nSaved Parquet: {output_parquet_path}")
        print(f"  Size: {parq_size:,} bytes ({parq_size / (1024*1024):.2f} MB)")
        print(f"  SHA-256: {parq_sha}")

    return na_df


def main():
    parser = argparse.ArgumentParser(description="Extract North Atlantic subset from IBTrACS CSV.")
    parser.add_argument(
        "--input",
        "-i",
        default="data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv",
        help="Input raw IBTrACS CSV",
    )
    parser.add_argument(
        "--output-csv",
        "-c",
        default="data/processed/ibtracs/ibtracs_na.csv",
        help="Output North Atlantic CSV path",
    )
    parser.add_argument(
        "--output-parquet",
        "-p",
        default="data/processed/ibtracs/ibtracs_na.parquet",
        help="Output North Atlantic Parquet path",
    )
    args = parser.parse_args()

    extract_north_atlantic_subset(
        raw_csv_path=args.input,
        output_csv_path=args.output_csv,
        output_parquet_path=args.output_parquet,
    )


if __name__ == "__main__":
    main()
