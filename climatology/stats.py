"""
Statistical Computation Engine for Climatology
Implements exact category classification, exceedance distributions, weighted
quantiles, circular statistics, compass histograms, and deterministic shortest 50% arcs.
"""

import math
from typing import Dict, List, Optional, Sequence, Tuple
import numpy as np

# Ordered intensity categories
CATEGORIES = ("TD", "TS", "C1", "C2", "C3", "C4", "C5")
CATEGORY_SCORES = {
    "TD": -1.0,
    "TS": 0.0,
    "C1": 1.0,
    "C2": 2.0,
    "C3": 3.0,
    "C4": 4.0,
    "C5": 5.0,
}

# Fixed 5-knot speed bins from 0 to 60+ (13 bins)
SPEED_BINS = (
    "0-5",
    "5-10",
    "10-15",
    "15-20",
    "20-25",
    "25-30",
    "30-35",
    "35-40",
    "40-45",
    "45-50",
    "50-55",
    "55-60",
    "60+",
)

# 8 compass sectors (45 degrees each)
COMPASS_SECTORS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def classify_wind_category(wind_kt: float) -> str:
    """
    Classify maximum sustained wind in knots into NHC category:
    TD: < 34 kt
    TS: 34 - 63 kt
    C1: 64 - 82 kt
    C2: 83 - 95 kt
    C3: 96 - 112 kt
    C4: 113 - 136 kt
    C5: >= 137 kt
    """
    if wind_kt < 34.0:
        return "TD"
    elif wind_kt < 64.0:
        return "TS"
    elif wind_kt <= 82.0:
        return "C1"
    elif wind_kt <= 95.0:
        return "C2"
    elif wind_kt <= 112.0:
        return "C3"
    elif wind_kt <= 136.0:
        return "C4"
    else:
        return "C5"


def compute_intensity_stats(
    peak_winds: Sequence[float],
) -> Tuple[
    int,
    Dict[str, int],
    Dict[str, Optional[float]],
    Dict[str, Optional[float]],
    Optional[float],
    Optional[float],
]:
    """
    Compute intensity statistics from a sequence of peak winds (one per eligible storm in cell).

    Returns:
    - storm_count: int
    - exact_counts: dict[str, int]
    - pmf: dict[str, float | None]
    - exceedance: dict[str, float | None]
    - mean_category_score: float | None
    - mean_peak_wind_kt: float | None
    """
    counts = {cat: 0 for cat in CATEGORIES}
    storm_count = len(peak_winds)

    if storm_count == 0:
        pmf = {cat: None for cat in CATEGORIES}
        exceedance = {cat: None for cat in CATEGORIES}
        return 0, counts, pmf, exceedance, None, None

    for wind in peak_winds:
        cat = classify_wind_category(wind)
        counts[cat] += 1

    # PMF
    pmf = {cat: counts[cat] / storm_count for cat in CATEGORIES}

    # Exceedance by reverse cumulative sum
    exceedance: Dict[str, Optional[float]] = {}
    running_count = 0
    for cat in reversed(CATEGORIES):
        running_count += counts[cat]
        exceedance[cat] = running_count / storm_count

    # Mean category score (-1 to 5)
    mean_score = sum(counts[cat] * CATEGORY_SCORES[cat] for cat in CATEGORIES) / storm_count

    # Mean peak wind in knots
    mean_wind = float(sum(peak_winds)) / storm_count

    return storm_count, counts, pmf, exceedance, mean_score, mean_wind


def compute_speed_quantiles(
    speeds: Sequence[float],
    weights: Sequence[float],
) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[float], Optional[float]]:
    """
    Calculate weighted speed quantiles (mean, Q25, median, Q75, IQR) in knots.
    Uses first ordered speed whose cumulative weight reaches requested fraction.
    """
    if len(speeds) == 0 or len(weights) == 0:
        return None, None, None, None, None

    total_weight = sum(weights)
    if total_weight <= 0:
        return None, None, None, None, None

    mean_speed = sum(s * w for s, w in zip(speeds, weights)) / total_weight

    # Sort speeds ascending with weights
    sorted_pairs = sorted(zip(speeds, weights), key=lambda x: x[0])
    ordered_speeds = [p[0] for p in sorted_pairs]
    ordered_weights = [p[1] for p in sorted_pairs]

    cum_weights = np.cumsum(ordered_weights)

    def find_quantile(q: float) -> float:
        target = q * total_weight
        idx = int(np.searchsorted(cum_weights, target, side="left"))
        idx = min(idx, len(ordered_speeds) - 1)
        return float(ordered_speeds[idx])

    q25 = find_quantile(0.25)
    median = find_quantile(0.50)
    q75 = find_quantile(0.75)
    iqr = q75 - q25

    return mean_speed, q25, median, q75, iqr


def compute_speed_histogram(
    speeds: Sequence[float],
    weights: Sequence[float],
) -> Tuple[Dict[str, float], Dict[str, Optional[float]]]:
    """
    Compute fixed 13-bin speed histogram in storm-hours and PMF.
    Bins: 5-knot intervals from 0 to 60 with 60+ overflow.
    """
    hist_hours = {b: 0.0 for b in SPEED_BINS}
    total_hours = sum(weights)

    for speed, weight in zip(speeds, weights):
        bin_idx = min(12, max(0, int(math.floor(speed / 5.0))))
        hist_hours[SPEED_BINS[bin_idx]] += weight

    if total_hours > 0:
        hist_pmf = {b: hist_hours[b] / total_hours for b in SPEED_BINS}
    else:
        hist_pmf = {b: None for b in SPEED_BINS}

    return hist_hours, hist_pmf


def compute_circular_mean_and_length(
    headings_deg: Sequence[float],
    weights: Sequence[float],
) -> Tuple[Optional[float], Optional[float]]:
    """
    Calculate circular mean in degrees [0, 360) and resultant length R on [0, 1].
    Returns (None, 0.0) if resultant length is numerically zero or total weight is zero.
    """
    if len(headings_deg) == 0 or len(weights) == 0:
        return None, None

    total_weight = sum(weights)
    if total_weight <= 0:
        return None, None

    sin_sum = sum(w * math.sin(math.radians(deg)) for deg, w in zip(headings_deg, weights))
    cos_sum = sum(w * math.cos(math.radians(deg)) for deg, w in zip(headings_deg, weights))

    resultant_length = math.hypot(sin_sum, cos_sum) / total_weight

    if resultant_length < 1e-6:
        return None, float(resultant_length)

    mean_angle = (math.degrees(math.atan2(sin_sum, cos_sum)) + 360.0) % 360.0
    return mean_angle, float(resultant_length)


def compute_compass_histogram(
    headings_deg: Sequence[float],
    weights: Sequence[float],
) -> Tuple[Dict[str, float], Dict[str, Optional[float]]]:
    """
    Compute 8-sector compass histogram in storm-hours and PMF.
    Sectors:
    N:  [337.5, 360) U [0, 22.5)
    NE: [22.5, 67.5)
    E:  [67.5, 112.5)
    SE: [112.5, 157.5)
    S:  [157.5, 202.5)
    SW: [202.5, 247.5)
    W:  [247.5, 292.5)
    NW: [292.5, 337.5)
    """
    hist_hours = {s: 0.0 for s in COMPASS_SECTORS}
    total_hours = sum(weights)

    for deg, weight in zip(headings_deg, weights):
        norm_deg = (deg % 360.0 + 360.0) % 360.0
        sector_idx = int(math.floor(((norm_deg + 22.5) % 360.0) / 45.0))
        sector_name = COMPASS_SECTORS[sector_idx]
        hist_hours[sector_name] += weight

    if total_hours > 0:
        hist_pmf = {s: hist_hours[s] / total_hours for s in COMPASS_SECTORS}
    else:
        hist_pmf = {s: None for s in COMPASS_SECTORS}

    return hist_hours, hist_pmf


def compute_shortest_50_arc(
    headings_deg: Sequence[float],
    weights: Sequence[float],
) -> Optional[Tuple[float, float]]:
    """
    Find the shortest closed clockwise arc containing at least 50% of the total heading weight.
    Returns (start_deg, clockwise_width_deg) with the smallest normalized starting bearing
    as deterministic tie-break.
    Returns None if total heading weight is 0.
    """
    if len(headings_deg) == 0 or len(weights) == 0:
        return None

    # Aggregate weights for identical bearings
    angle_weight_map: Dict[float, float] = {}
    for deg, w in zip(headings_deg, weights):
        if w > 0:
            norm_deg = round((deg % 360.0 + 360.0) % 360.0, 4)
            angle_weight_map[norm_deg] = angle_weight_map.get(norm_deg, 0.0) + w

    if not angle_weight_map:
        return None

    total_weight = sum(angle_weight_map.values())
    target_weight = 0.5 * total_weight

    unique_angles = sorted(angle_weight_map.keys())
    m = len(unique_angles)

    if m == 1:
        return unique_angles[0], 0.0

    # Test each angle as candidate starting point
    best_width = 360.0
    best_start = 360.0

    for i in range(m):
        start_angle = unique_angles[i]
        cum_w = 0.0
        width = 0.0

        for j in range(m):
            idx = (i + j) % m
            cand_angle = unique_angles[idx]
            cum_w += angle_weight_map[cand_angle]
            if j == 0:
                width = 0.0
            else:
                width = (cand_angle - start_angle) % 360.0
                if width == 0.0:
                    width = 360.0

            if cum_w >= target_weight - 1e-9:
                break

        if width < best_width - 1e-6:
            best_width = width
            best_start = start_angle
        elif abs(width - best_width) <= 1e-6:
            # Deterministic tie-break: smallest starting bearing
            if start_angle < best_start:
                best_start = start_angle

    return round(best_start, 2), round(best_width, 2)
