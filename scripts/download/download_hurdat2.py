#!/usr/bin/env python3
"""
HURDAT2 Dataset Downloader
Acquires official NOAA NHC HURDAT2 North Atlantic text dataset and format documentation.
"""

import argparse
import hashlib
import os
import sys
import requests
from tqdm import tqdm

HURDAT_BASE_URL = "https://www.nhc.noaa.gov/data/hurdat"
DEFAULT_ATLANTIC_FILE = "hurdat2-1851-2025-092326.txt"
DOC_FILE = "hurdat2-format-atl-1851-2021.pdf"


def compute_sha256(filepath: str) -> str:
    """Compute SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def download_file(url: str, dest_path: str, force: bool = False) -> bool:
    """Download file with integrity checking and progress reporting."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)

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
            print(f"File already exists and size matches: {dest_path} ({local_size:,} bytes)")
            return True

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
    return True


def main():
    parser = argparse.ArgumentParser(description="Download HURDAT2 North Atlantic data from NOAA NHC.")
    parser.add_argument(
        "--filename",
        "-f",
        default=DEFAULT_ATLANTIC_FILE,
        help=f"HURDAT2 filename to download (default: {DEFAULT_ATLANTIC_FILE})",
    )
    parser.add_argument(
        "--output-dir",
        "-o",
        default="data/raw/hurdat2",
        help="Target raw directory (default: data/raw/hurdat2)",
    )
    parser.add_argument(
        "--include-doc",
        action="store_true",
        default=True,
        help="Also download the official format specification PDF",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing files",
    )
    args = parser.parse_args()

    url = f"{HURDAT_BASE_URL}/{args.filename}"
    dest = os.path.join(args.output_dir, args.filename)
    print(f"Downloading HURDAT2 Atlantic from: {url}")
    success = download_file(url, dest, force=args.force)

    if success and args.include_doc:
        doc_url = f"{HURDAT_BASE_URL}/{DOC_FILE}"
        doc_dest = os.path.join(args.output_dir, DOC_FILE)
        print(f"\nDownloading HURDAT2 Format Spec from: {doc_url}")
        download_file(doc_url, doc_dest, force=args.force)

    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
