#!/usr/bin/env python3
"""
HURDAT2 Dataset Downloader
Acquires official NOAA NHC HURDAT2 text datasets and format documentation
for both North Atlantic and Northeast/North Central Pacific basins.
"""

import argparse
import hashlib
import os
import sys
import requests
from tqdm import tqdm

HURDAT_BASE_URL = "https://www.nhc.noaa.gov/data/hurdat"

FILES = {
    "atlantic": {
        "data": "hurdat2-1851-2025-092326.txt",
        "doc": "hurdat2-format-atl-1851-2021.pdf",
        "sha256": "75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4",
    },
    "pacific": {
        "data": "hurdat2-nepac-1949-2025-092926.txt",
        "doc": "hurdat2-format-nencpac-1949-2021.pdf",
        "sha256": "caece626f7038db64a803a73f5985b563693f0130f3ff16b4b0a0a93c7aa0507",
    },
}


def compute_sha256(filepath: str) -> str:
    """Compute SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def download_file(url: str, dest_path: str, expected_sha256: str = None, force: bool = False) -> bool:
    """Download file with integrity checking and progress reporting."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)

    if os.path.exists(dest_path) and not force:
        local_sha = compute_sha256(dest_path)
        if expected_sha256 and local_sha == expected_sha256:
            print(f"File already exists with valid SHA-256: {dest_path}")
            return True
        elif not expected_sha256:
            print(f"File already exists: {dest_path}")
            return True

    try:
        head_resp = requests.head(url, timeout=15, allow_redirects=True)
        head_resp.raise_for_status()
    except Exception as e:
        print(f"Error connecting to {url}: {e}", file=sys.stderr)
        return False

    total_size = int(head_resp.headers.get("content-length", 0))

    resp = requests.get(url, stream=True, timeout=30)
    resp.raise_for_status()

    desc = os.path.basename(dest_path)
    with open(dest_path, "wb") as f, tqdm(
        total=total_size,
        unit="B",
        unit_scale=True,
        unit_divisor=1024,
        desc=desc,
        ncols=90,
    ) as pbar:
        for chunk in resp.iter_content(chunk_size=1024 * 512):
            if chunk:
                f.write(chunk)
                pbar.update(len(chunk))

    final_size = os.path.getsize(dest_path)
    checksum = compute_sha256(dest_path)
    print(f"Successfully downloaded: {dest_path}")
    print(f"  Size: {final_size:,} bytes")
    print(f"  SHA-256: {checksum}")

    if expected_sha256 and checksum != expected_sha256:
        print(f"WARNING: SHA-256 mismatch! Expected {expected_sha256}, got {checksum}", file=sys.stderr)
        return False
    return True


def main():
    default_dir = "Storm_Data/raw/hurdat2" if os.path.exists("Storm_Data") else "data/raw/hurdat2"

    parser = argparse.ArgumentParser(description="Download HURDAT2 datasets from NOAA NHC.")
    parser.add_argument(
        "--basin",
        "-b",
        choices=["all", "atlantic", "pacific"],
        default="all",
        help="Basin to download (default: all)",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default=default_dir,
        help=f"Target raw directory (default: {default_dir})",
    )
    parser.add_argument(
        "--include-doc",
        action="store_true",
        default=True,
        help="Also download official format specification PDFs",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files",
    )
    args = parser.parse_args()

    basins = ["atlantic", "pacific"] if args.basin == "all" else [args.basin]
    all_success = True

    for basin in basins:
        info = FILES[basin]
        data_url = f"{HURDAT_BASE_URL}/{info['data']}"
        data_dest = os.path.join(args.output_dir, info["data"])
        print(f"\nDownloading HURDAT2 {basin.title()} from: {data_url}")
        success = download_file(data_url, data_dest, expected_sha256=info.get("sha256"), force=args.force)
        if not success:
            all_success = False

        if success and args.include_doc and "doc" in info:
            doc_url = f"{HURDAT_BASE_URL}/{info['doc']}"
            doc_dest = os.path.join(args.output_dir, info["doc"])
            print(f"Downloading HURDAT2 {basin.title()} Format Spec from: {doc_url}")
            download_file(doc_url, doc_dest, force=args.force)

    sys.exit(0 if all_success else 1)


if __name__ == "__main__":
    main()
