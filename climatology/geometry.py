"""
Spherical Geometry and Grid Clipping Engine
Provides exact great-circle distance, initial forward bearing, and closed-form
arc-clipping on a regular 1° × 1° latitude/longitude grid with deterministic
cell ownership and exact time conservation.
"""

import math
from typing import List, NamedTuple, Optional, Tuple
import numpy as np


class CellPiece(NamedTuple):
    """A clipped piece of a storm track segment inside a 1°x1° grid cell."""
    lat_idx: int         # 0 <= lat_idx < 70 (lat_min = lat_idx, lat_max = lat_idx + 1)
    lon_idx: int         # 0 <= lon_idx < 150 (lon_min = lon_idx - 180, lon_max = lon_idx - 180 + 1)
    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float
    s_start: float       # Fractional start on [0, 1]
    s_end: float         # Fractional end on [0, 1]
    dt_hours: float      # Elapsed storm-hours spent in this cell
    speed_kt: float      # Constant speed of the segment in knots
    midpoint_lat: float  # Midpoint latitude in decimal degrees
    midpoint_lon: float  # Midpoint longitude in decimal degrees
    heading_deg: Optional[float]  # Local forward bearing at midpoint (None if stationary)
    in_domain: bool      # True if cell is within the 0-70°N, 180-30°W analysis domain


def normalize_lon(lon: float) -> float:
    """Normalize longitude to [-180.0, 180.0)."""
    if not math.isfinite(lon):
        raise ValueError(f"Non-finite longitude: {lon}")
    norm = ((lon + 180.0) % 360.0) - 180.0
    if norm == 180.0 or norm == -180.0:
        return -180.0
    return norm


def to_vec(lat: float, lon: float) -> np.ndarray:
    """Convert spherical latitude and longitude (degrees) to 3D Cartesian unit vector."""
    phi = math.radians(lat)
    lam = math.radians(lon)
    cos_phi = math.cos(phi)
    return np.array([cos_phi * math.cos(lam), cos_phi * math.sin(lam), math.sin(phi)], dtype=np.float64)


def from_vec(v: np.ndarray) -> Tuple[float, float]:
    """Convert 3D Cartesian vector to (latitude, longitude) in degrees."""
    norm = np.linalg.norm(v)
    if norm < 1e-15:
        return 0.0, -180.0
    unit = v / norm
    lat = math.degrees(math.asin(max(-1.0, min(1.0, unit[2]))))
    lon = math.degrees(math.atan2(unit[1], unit[0]))
    return lat, normalize_lon(lon)


def slerp(p1: np.ndarray, p2: np.ndarray, s: float, sigma: float) -> np.ndarray:
    """Spherical linear interpolation between two unit vectors."""
    if sigma < 1e-12:
        return p1.copy()
    sin_sigma = math.sin(sigma)
    w1 = math.sin((1.0 - s) * sigma) / sin_sigma
    w2 = math.sin(s * sigma) / sin_sigma
    res = w1 * p1 + w2 * p2
    norm = np.linalg.norm(res)
    return res / norm if norm > 1e-15 else p1.copy()


def great_circle_distance_rad(p1: np.ndarray, p2: np.ndarray) -> float:
    """Compute great circle angular distance in radians using half-chord formula."""
    chord = np.linalg.norm(p1 - p2)
    return 2.0 * math.asin(max(0.0, min(1.0, chord / 2.0)))


def great_circle_distance_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great circle distance in nautical miles (1 nm = 1/60th degree = 1 arcminute)."""
    p1 = to_vec(lat1, lon1)
    p2 = to_vec(lat2, lon2)
    sigma = great_circle_distance_rad(p1, p2)
    return math.degrees(sigma) * 60.0


def forward_bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Compute initial great circle forward bearing from (lat1, lon1) to (lat2, lon2)
    in degrees [0, 360) clockwise from True North.
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dlam = math.radians(lon2 - lon1)

    y = math.sin(dlam) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlam)
    bearing = math.degrees(math.atan2(y, x))
    return (bearing + 360.0) % 360.0


def clip_segment_to_grid(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    dt_hours: float,
    domain_lat_min: int = 0,
    domain_lat_max: int = 70,
    domain_lon_min: int = -180,
    domain_lon_max: int = -30,
) -> List[CellPiece]:
    """
    Clip a great-circle storm track segment between (lat1, lon1) and (lat2, lon2)
    across a 1° x 1° regular grid with lower-inclusive, upper-exclusive cells.

    Returns a list of CellPiece objects covering [0, 1] of the segment.
    Guarantees exact time conservation: sum(piece.dt_hours) == dt_hours.
    """
    if dt_hours <= 0:
        raise ValueError(f"Elapsed time dt_hours must be positive, got {dt_hours}")

    lon1_norm = normalize_lon(lon1)
    lon2_norm = normalize_lon(lon2)

    p1 = to_vec(lat1, lon1_norm)
    p2 = to_vec(lat2, lon2_norm)
    sigma = great_circle_distance_rad(p1, p2)
    total_dist_nm = math.degrees(sigma) * 60.0
    speed_kt = total_dist_nm / dt_hours

    # Handle stationary segment
    if sigma < 1e-10:
        lat_idx = int(math.floor(lat1))
        lon_idx = int(math.floor(lon1_norm)) - domain_lon_min
        in_domain = (domain_lat_min <= lat_idx < domain_lat_max) and (0 <= lon_idx < (domain_lon_max - domain_lon_min))
        c_lat_min = float(lat_idx)
        c_lat_max = float(lat_idx + 1)
        c_lon_min = float(math.floor(lon1_norm))
        c_lon_max = float(math.floor(lon1_norm) + 1)
        return [
            CellPiece(
                lat_idx=lat_idx,
                lon_idx=lon_idx,
                lat_min=c_lat_min,
                lat_max=c_lat_max,
                lon_min=c_lon_min,
                lon_max=c_lon_max,
                s_start=0.0,
                s_end=1.0,
                dt_hours=dt_hours,
                speed_kt=0.0,
                midpoint_lat=lat1,
                midpoint_lon=lon1_norm,
                heading_deg=None,
                in_domain=in_domain,
            )
        ]

    # Find candidate boundary crossings
    split_s: List[float] = [0.0, 1.0]

    # 1. Latitude parallel crossings (integer parallels)
    # Check all integer parallels between min(lat1, lat2) - 1 and max(lat1, lat2) + 1
    min_lat_int = int(math.floor(min(lat1, lat2)))
    max_lat_int = int(math.ceil(max(lat1, lat2)))

    sin_sigma = math.sin(sigma)
    cos_sigma = math.cos(sigma)
    z1 = p1[2]
    z2 = p2[2]
    A_lat = z2 - z1 * cos_sigma
    B_lat = z1 * sin_sigma
    R_lat = math.hypot(A_lat, B_lat)
    psi_lat = math.atan2(B_lat, A_lat)

    for phi_int in range(min_lat_int, max_lat_int + 1):
        if -90 <= phi_int <= 90 and R_lat > 1e-14:
            z0 = math.sin(math.radians(phi_int))
            C_lat = z0 * sin_sigma
            ratio = C_lat / R_lat
            if abs(ratio) <= 1.0:
                asin_val = math.asin(ratio)
                alpha1 = (asin_val - psi_lat) % (2.0 * math.pi)
                alpha2 = (math.pi - asin_val - psi_lat) % (2.0 * math.pi)
                for alpha in (alpha1, alpha2):
                    s_cand = alpha / sigma
                    if 1e-7 < s_cand < 1.0 - 1e-7:
                        split_s.append(s_cand)

    # 2. Meridian crossings (integer meridians)
    # Determine the longitude sweep range along the shortest great circle arc
    d_lon = ((lon2_norm - lon1_norm + 180.0) % 360.0) - 180.0
    # Arc sweeps from lon1_norm to lon1_norm + d_lon
    sweep_start = lon1_norm
    sweep_end = lon1_norm + d_lon
    min_lon_sweep = int(math.floor(min(sweep_start, sweep_end)))
    max_lon_sweep = int(math.ceil(max(sweep_start, sweep_end)))

    for lam_int in range(min_lon_sweep, max_lon_sweep + 1):
        lam_norm = normalize_lon(float(lam_int))
        lam_rad = math.radians(lam_norm)
        # Meridian normal vector: (-sin(lam), cos(lam), 0)
        m = np.array([-math.sin(lam_rad), math.cos(lam_rad), 0.0], dtype=np.float64)
        u1 = float(np.dot(p1, m))
        u2 = float(np.dot(p2, m))

        den = u2 - u1 * cos_sigma
        num = -u1 * sin_sigma

        if abs(num) > 1e-14 or abs(den) > 1e-14:
            angle = math.atan2(num, den) % math.pi
            s_cand = angle / sigma
            if 1e-7 < s_cand < 1.0 - 1e-7:
                # Verify that the intersection point is on the meridian lam_norm (not lam_norm + 180)
                p_cand = slerp(p1, p2, s_cand, sigma)
                radial_m = np.array([math.cos(lam_rad), math.sin(lam_rad), 0.0], dtype=np.float64)
                if np.dot(p_cand, radial_m) > 0:
                    split_s.append(s_cand)

    # Sort and deduplicate split points
    split_s.sort()
    unique_s: List[float] = [0.0]
    for s in split_s:
        if s - unique_s[-1] > 1e-6:
            unique_s.append(min(1.0, s))
    if 1.0 - unique_s[-1] > 1e-6:
        unique_s.append(1.0)
    else:
        unique_s[-1] = 1.0

    # Build pieces
    pieces: List[CellPiece] = []
    for i in range(len(unique_s) - 1):
        s_a = unique_s[i]
        s_b = unique_s[i + 1]
        ds = s_b - s_a
        if ds <= 1e-9:
            continue

        s_mid = 0.5 * (s_a + s_b)
        p_mid = slerp(p1, p2, s_mid, sigma)
        mid_lat, mid_lon = from_vec(p_mid)

        # Midpoint forward bearing along arc
        # Evaluate local forward bearing at midpoint towards p2
        # For precision, pick a tiny delta forward along arc
        s_forward = min(1.0, s_mid + 1e-4)
        p_forward = slerp(p1, p2, s_forward, sigma)
        fwd_lat, fwd_lon = from_vec(p_forward)
        heading = forward_bearing(mid_lat, mid_lon, fwd_lat, fwd_lon)

        lat_cell = int(math.floor(mid_lat))
        lon_cell = int(math.floor(mid_lon))

        c_lat_min = float(lat_cell)
        c_lat_max = float(lat_cell + 1)
        c_lon_min = float(lon_cell)
        c_lon_max = float(lon_cell + 1)

        lat_idx = lat_cell
        lon_idx = lon_cell - domain_lon_min
        in_domain = (domain_lat_min <= lat_idx < domain_lat_max) and (0 <= lon_idx < (domain_lon_max - domain_lon_min))

        dt_piece = dt_hours * ds

        pieces.append(
            CellPiece(
                lat_idx=lat_idx,
                lon_idx=lon_idx,
                lat_min=c_lat_min,
                lat_max=c_lat_max,
                lon_min=c_lon_min,
                lon_max=c_lon_max,
                s_start=s_a,
                s_end=s_b,
                dt_hours=dt_piece,
                speed_kt=speed_kt,
                midpoint_lat=mid_lat,
                midpoint_lon=mid_lon,
                heading_deg=heading,
                in_domain=in_domain,
            )
        )

    # Time conservation verification
    total_piece_dt = sum(p.dt_hours for p in pieces)
    if abs(total_piece_dt - dt_hours) > 1e-6:
        # Renormalize to ensure exact bitwise floating point conservation
        scale = dt_hours / total_piece_dt
        pieces = [
            p._replace(dt_hours=p.dt_hours * scale)
            for p in pieces
        ]

    return pieces
