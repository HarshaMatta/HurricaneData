#!/usr/bin/env python3
"""
IBTrACS Dataset Downloader
Acquires official IBTrACS v04r01 CSV files from NOAA NCEI with resume capability and byte integrity checking.
"""

import argparse
import os
import sys
import requests
from tqdm import tqdm

BASE_URL = "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv"

DATASET_FILENAMES = {
    "since1980": "ibtracs.since1980.list.v04r01.csv",
    "all": "ibtracs.ALL.list.v04r01.csv",
    "active": "ibtracs.ACTIVE.list.v04r01.csv",
    "last3years": "ibtracs.last3years.list.v04r01.csv",
    "wp": "ibtracs.WP.list.v04r01.csv",
    "na": "ibtracs.NA.list.v04r01.csv",
    "ep": "ibtracs.EP.list.v04r01.csv",
    "ni": "ibtracs.NI.list.v04r01.csv",
    "si": "ibtracs.SI.list.v04r01.csv",
    "sp": "ibtracs.SP.list.v04r01.csv",
    "sa": "ibtracs.SA.list.v04r01.csv",
    "mapping": "IBTrACS_SerialNumber_NameMapping_v04r01_20261112.txt",
}


def download_file(url: str, dest_path: str, force: bool = False) -> bool:
    """Download a file with HTTP Range resume support and progress tracking."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)

    # Check remote headers
    try:
        head_resp = requests.head(url, timeout=15, allow_redirects=True)
        head_resp.raise_for_status()
    except Exception as e:
        print(f"Error connecting to {url}: {e}", file=sys.stderr)
        return False

    total_size = int(head_resp.headers.get("content-length", 0))

    if os.path.exists(dest_path) and not force:
        local_size = os.path.getsize(dest_path)
        if total_size > 0 and local_size == total_size:
            print(f"File already downloaded and verified: {dest_path} ({local_size:,} bytes)")
            return True
        elif total_size > 0 and local_size > total_size:
            print(f"Existing file is larger than remote, restarting download: {dest_path}")
            os.remove(dest_path)

    # Resume support
    initial_pos = os.path.getsize(dest_path) if os.path.exists(dest_path) and not force else 0
    headers = {"Range": f"bytes={initial_pos}-"} if initial_pos > 0 else {}

    mode = "ab" if initial_pos > 0 else "wb"
    resp = requests.get(url, headers=headers, stream=True, timeout=30)

    # If server doesn't support Range, start over
    if initial_pos > 0 and resp.status_code != 206:
        mode = "wb"
        initial_pos = 0

    resp.raise_for_status()

    desc = os.path.basename(dest_path)
    with open(dest_path, mode) as f, tqdm(
        total=total_size,
        initial=initial_pos,
        unit="B",
        unit_scale=True,
        unit_divisor=1024,
        desc=desc,
        ncols=90,
    ) as pbar:
        for chunk in resp.iter_content(chunk_size=1024 * 1024):  # 1MB chunks
            if chunk:
                f.write(chunk)
                pbar.update(len(chunk))

    final_size = os.path.getsize(dest_path)
    if total_size > 0 and final_size != total_size:
        print(f"Warning: File size mismatch for {dest_path}! Expected {total_size}, got {final_size}", file=sys.stderr)
        return False

    print(f"Successfully downloaded: {dest_path} ({final_size:,} bytes)")
    return True


def main():
    parser = argparse.ArgumentParser(description="Download IBTrACS v04r01 datasets from NOAA NCEI.")
    parser.add_argument(
        "--dataset",
        "-d",
        default="since1980",
        choices=list(DATASET_FILENAMES.keys()),
        help="Dataset to download (default: since1980)",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default="data/raw/ibtracs",
        help="Target directory (default: data/raw/ibtracs)",
    )
    parser.add_argument(
        "--force",
        "-f",
        action="store_true",
        help="Overwrite existing files even if size matches",
    )
    args = parser.parse_args()

    filename = DATASET_FILENAMES[args.dataset.lower()]
    url = f"{BASE_URL}/{filename}"
    dest_path = os.path.join(args.output_dir, filename)

    print(f"Target URL: {url}")
    print(f"Destination: {dest_path}")

    success = download_file(url, dest_path, force=args.force)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
