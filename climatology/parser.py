"""
HURDAT2 ASCII Parser and Data Auditor
Parses official NOAA NHC HURDAT2 best-track files for North Atlantic and
Northeast/North Central Pacific, standardizes units and UTC timestamps,
filters eligible tropical fixes, and audits non-tropical exclusions.
"""

from datetime import datetime, timezone
import hashlib
import math
import os
from typing import Any, Dict, Generator, List, NamedTuple, Optional, Set, Tuple


class StormHeader(NamedTuple):
    storm_id: str
    name: str
    season: int
    header_count: int
    basin: str


class ObservationFix(NamedTuple):
    storm_id: str
    timestamp: datetime
    record_identifier: Optional[str]
    status: str
    latitude: float
    longitude: float
    wind_kt: Optional[float]
    pressure_mb: Optional[float]
    is_tropical: bool
    is_valid_wind: bool


class ParseAudit(NamedTuple):
    total_storms: int
    total_fixes: int
    eligible_tropical_fixes: int
    excluded_non_tropical_fixes: int
    missing_wind_fixes: int
    excluded_by_status: Dict[str, int]
    wind_status_inconsistencies: List[Dict[str, Any]]
    duplicates: int


def compute_sha256(filepath: str) -> str:
    """Compute SHA-256 checksum of a file."""
    sha256 = hashlib.sha256()
    with open(filepath, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def parse_hurdat2_file(
    filepath: str,
) -> Tuple[List[StormHeader], List[ObservationFix], ParseAudit]:
    """
    Parse a raw HURDAT2 ASCII file into standardized storm headers and observation fixes.
    Applies strict validation, filters tropical statuses (TD, TS, HU), and collects
    audit statistics.
    """
    storms: List[StormHeader] = []
    observations: List[ObservationFix] = []

    excluded_by_status: Dict[str, int] = {}
    inconsistencies: List[Dict[str, Any]] = []
    seen_keys: Set[Tuple[str, datetime]] = set()
    duplicate_count = 0
    missing_wind_count = 0

    current_storm: Optional[StormHeader] = None
    expected_obs = 0
    actual_obs = 0

    with open(filepath, "r", encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue

            parts = [p.strip() for p in line.split(",")]

            # Header check: starts with AL, EP, or CP and has 8-character ID
            if len(parts) >= 3 and len(parts[0]) == 8 and parts[0][:2] in ("AL", "EP", "CP"):
                if current_storm is not None:
                    if actual_obs != expected_obs:
                        print(
                            f"Warning: Storm {current_storm.storm_id} expected {expected_obs} obs, got {actual_obs}"
                        )
                storm_id = parts[0]
                name = parts[1]
                expected_obs = int(parts[2])
                season = int(storm_id[4:8])
                basin = "atlantic" if storm_id.startswith("AL") else "pacific"

                current_storm = StormHeader(
                    storm_id=storm_id,
                    name=name,
                    season=season,
                    header_count=expected_obs,
                    basin=basin,
                )
                storms.append(current_storm)
                actual_obs = 0
            else:
                # Observation line
                if current_storm is None:
                    continue
                actual_obs += 1

                date_str = parts[0]
                time_str = parts[1]
                rec_id = parts[2] if len(parts) > 2 and parts[2] else None
                status = parts[3].upper() if len(parts) > 3 else "UN"

                # Parse timestamp
                try:
                    dt = datetime(
                        int(date_str[:4]),
                        int(date_str[4:6]),
                        int(date_str[6:8]),
                        int(time_str[:2]),
                        int(time_str[2:4]),
                        tzinfo=timezone.utc,
                    )
                except Exception as e:
                    print(f"Error parsing date/time at line {line_num}: {e}")
                    continue

                # Check duplicate
                key = (current_storm.storm_id, dt)
                if key in seen_keys:
                    duplicate_count += 1
                seen_keys.add(key)

                # Coordinates
                lat_raw = parts[4]
                lon_raw = parts[5]
                lat = float(lat_raw[:-1]) * (-1.0 if lat_raw[-1].upper() == "S" else 1.0)
                lon = float(lon_raw[:-1]) * (-1.0 if lon_raw[-1].upper() == "W" else 1.0)
                # Normalize longitude to [-180, 180)
                lon = ((lon + 180.0) % 360.0) - 180.0
                if lon == 180.0:
                    lon = -180.0

                # Wind (kt)
                wind_raw = int(parts[6])
                if wind_raw >= 0:
                    wind_kt = float(wind_raw)
                    is_valid_wind = True
                else:
                    wind_kt = None
                    is_valid_wind = False
                    missing_wind_count += 1

                # Pressure (mb)
                pres_raw = int(parts[7])
                pressure_mb = float(pres_raw) if pres_raw > 0 else None

                # Tropical classification check: TD, TS, HU
                is_tropical = status in ("TD", "TS", "HU")

                if not is_tropical:
                    excluded_by_status[status] = excluded_by_status.get(status, 0) + 1
                else:
                    # Audit wind/status inconsistencies
                    if is_valid_wind:
                        if status == "TD" and wind_kt >= 34.0:
                            inconsistencies.append({
                                "storm_id": current_storm.storm_id,
                                "timestamp": dt.isoformat(),
                                "status": status,
                                "wind_kt": wind_kt,
                                "issue": "TD with wind >= 34 kt",
                            })
                        elif status == "TS" and (wind_kt < 34.0 or wind_kt >= 64.0):
                            inconsistencies.append({
                                "storm_id": current_storm.storm_id,
                                "timestamp": dt.isoformat(),
                                "status": status,
                                "wind_kt": wind_kt,
                                "issue": f"TS with wind {wind_kt} kt out of [34, 63] range",
                            })
                        elif status == "HU" and wind_kt < 64.0:
                            inconsistencies.append({
                                "storm_id": current_storm.storm_id,
                                "timestamp": dt.isoformat(),
                                "status": status,
                                "wind_kt": wind_kt,
                                "issue": f"HU with wind {wind_kt} kt < 64 kt",
                            })

                observations.append(
                    ObservationFix(
                        storm_id=current_storm.storm_id,
                        timestamp=dt,
                        record_identifier=rec_id,
                        status=status,
                        latitude=lat,
                        longitude=lon,
                        wind_kt=wind_kt,
                        pressure_mb=pressure_mb,
                        is_tropical=is_tropical,
                        is_valid_wind=is_valid_wind,
                    )
                )

    eligible_count = sum(1 for o in observations if o.is_tropical)
    excluded_count = len(observations) - eligible_count

    audit = ParseAudit(
        total_storms=len(storms),
        total_fixes=len(observations),
        eligible_tropical_fixes=eligible_count,
        excluded_non_tropical_fixes=excluded_count,
        missing_wind_fixes=missing_wind_count,
        excluded_by_status=excluded_by_status,
        wind_status_inconsistencies=inconsistencies,
        duplicates=duplicate_count,
    )

    return storms, observations, audit
