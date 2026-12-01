"""
Climatology Lookup Engine and Bulk Spatial Access
Provides O(1) arithmetic grid querying via typed CellClimatology dataclass
and 2D grid layer extraction for interactive maps and spatial analytics.
"""

import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple, Union
import numpy as np

from .geometry import normalize_lon
from .models import (
    CellBounds,
    CellClimatology,
    HeadingArc,
    HeadingStatistics,
    IntensityStatistics,
    MotionStatistics,
    SourceCoverage,
    SpeedStatistics,
)
from .stats import CATEGORIES, COMPASS_SECTORS, SPEED_BINS

DOMAIN_LAT_MIN = 0
DOMAIN_LAT_MAX = 70
DOMAIN_LON_MIN = -180
DOMAIN_LON_MAX = -30

DEFAULT_NPZ_PATH = "Storm_Data/final/climatology_v1.npz"
DEFAULT_MANIFEST_PATH = "Storm_Data/final/climatology_manifest_v1.json"


def canonicalize_basin(basin: str) -> str:
    """Normalize user basin input to canonical 'atlantic' or 'pacific'."""
    b = basin.strip().lower()
    if b in ("atlantic", "al", "natl", "north_atlantic"):
        return "atlantic"
    elif b in ("pacific", "ep", "cp", "nepac", "east_pacific", "central_pacific"):
        return "pacific"
    else:
        raise ValueError(f"Unknown basin '{basin}'. Valid basins are 'atlantic' and 'pacific'.")


def canonicalize_window(window: str) -> str:
    """Normalize historical window string."""
    w = window.strip().lower()
    if w in ("all", "full", "since_1851", "1851"):
        return "since_1851"
    elif w in ("since_1944", "1944", "recon", "aircraft"):
        return "since_1944"
    elif w in ("since_1966", "1966", "satellite"):
        return "since_1966"
    elif w.endswith("s") and len(w) == 5 and w[:4].isdigit():
        return w
    elif w.isdigit() and len(w) == 4 and w.endswith("0"):
        return f"{w}s"
    else:
        return w


class Climatology:
    """
    In-memory Climatology engine loaded from precomputed NPZ artifact and manifest.
    Provides sub-millisecond warm lookups and bulk 2D layer extraction.
    """

    def __init__(
        self,
        npz_path: str = DEFAULT_NPZ_PATH,
        manifest_path: str = DEFAULT_MANIFEST_PATH,
    ):
        if not os.path.exists(npz_path):
            raise FileNotFoundError(
                f"Climatology artifact not found at '{npz_path}'. Run scripts/build_climatology.py first."
            )
        if not os.path.exists(manifest_path):
            raise FileNotFoundError(
                f"Climatology manifest not found at '{manifest_path}'."
            )

        self.npz_path = npz_path
        self.manifest_path = manifest_path

        with open(manifest_path, "r", encoding="utf-8") as f:
            self.manifest = json.load(f)

        # Load NPZ into memory
        self._data = dict(np.load(npz_path))

    def lookup(
        self,
        lat: float,
        lon: float,
        basin: str = "atlantic",
        window: str = "since_1966",
    ) -> CellClimatology:
        """
        Query climatology statistics for the 1°×1° grid cell containing (lat, lon).
        """
        # Validate coordinates
        if not math.isfinite(lat):
            raise ValueError(f"Non-finite latitude: {lat}")
        if not math.isfinite(lon):
            raise ValueError(f"Non-finite longitude: {lon}")

        lon_norm = normalize_lon(lon)

        if not (DOMAIN_LAT_MIN <= lat < DOMAIN_LAT_MAX):
            raise ValueError(
                f"Latitude {lat} is out of domain [{DOMAIN_LAT_MIN}, {DOMAIN_LAT_MAX}°N). Lower-inclusive, upper-exclusive."
            )
        if not (DOMAIN_LON_MIN <= lon_norm < DOMAIN_LON_MAX):
            raise ValueError(
                f"Longitude {lon} (normalized {lon_norm}) is out of domain [{DOMAIN_LON_MIN}, {DOMAIN_LON_MAX}°W). Lower-inclusive, upper-exclusive."
            )

        # Arithmetic cell index
        lat_idx = int(math.floor(lat))
        lon_idx = int(math.floor(lon_norm)) - DOMAIN_LON_MIN

        lat_min = float(lat_idx)
        lat_max = float(lat_idx + 1)
        lon_min = float(lat_min_lon := lon_idx + DOMAIN_LON_MIN)
        lon_max = float(lat_min_lon + 1)
        cell_bounds = CellBounds(lat_min=lat_min, lat_max=lat_max, lon_min=lon_min, lon_max=lon_max)

        canonical_basin = canonicalize_basin(basin)
        canonical_win = canonicalize_window(window)

        # Coverage metadata
        basin_meta = self.manifest.get("basins", {}).get(canonical_basin, {})
        cov_start = basin_meta.get("coverage_start", 1851 if canonical_basin == "atlantic" else 1949)
        cov_end = basin_meta.get("coverage_end", 2025)

        # Determine effective window
        win_meta = self.manifest.get("windows", {}).get(canonical_win, {})
        requested_start = win_meta.get("start_year", 1966)
        requested_end = win_meta.get("end_year", 2025)
        era_label = win_meta.get("era_labels", {}).get(canonical_basin, win_meta.get("label", None))

        eff_start = max(cov_start, requested_start)
        eff_end = min(cov_end, requested_end)

        source_cov = SourceCoverage(
            basin=canonical_basin,
            basin_coverage_start=cov_start,
            basin_coverage_end=cov_end,
            requested_window=window,
            effective_start_year=eff_start,
            effective_end_year=eff_end,
            era_label=era_label,
        )

        prefix = f"{canonical_basin}__{canonical_win}__"

        # Check if window is in precomputed dataset
        count_key = f"{prefix}intensity_storm_count"
        if count_key not in self._data:
            # Empty / unavailable window (e.g. pre-coverage Pacific decade)
            return self._empty_response(cell_bounds, canonical_basin, window, source_cov)

        # 1. Intensity Group
        storm_count = int(self._data[count_key][lat_idx, lon_idx])
        cat_counts_arr = self._data[f"{prefix}intensity_counts"][lat_idx, lon_idx]
        exact_counts = {cat: int(cat_counts_arr[i]) for i, cat in enumerate(CATEGORIES)}

        if storm_count > 0:
            pmf_arr = self._data[f"{prefix}intensity_pmf"][lat_idx, lon_idx]
            exceed_arr = self._data[f"{prefix}intensity_exceedance"][lat_idx, lon_idx]
            pmf = {cat: float(pmf_arr[i]) for i, cat in enumerate(CATEGORIES)}
            exceedance = {cat: float(exceed_arr[i]) for i, cat in enumerate(CATEGORIES)}
            mean_score = float(self._data[f"{prefix}intensity_mean_score"][lat_idx, lon_idx])
            mean_wind = float(self._data[f"{prefix}intensity_mean_peak_wind"][lat_idx, lon_idx])
            intensity_available = True
        else:
            pmf = {cat: None for cat in CATEGORIES}
            exceedance = {cat: None for cat in CATEGORIES}
            mean_score = None
            mean_wind = None
            intensity_available = False

        intensity_stats = IntensityStatistics(
            available=intensity_available,
            storm_count=storm_count,
            exact_counts=exact_counts,
            pmf=pmf,
            exceedance=exceedance,
            mean_category_score=mean_score,
            mean_peak_wind_kt=mean_wind,
        )

        # 2. Motion Group
        storm_hours = float(self._data[f"{prefix}speed_storm_hours"][lat_idx, lon_idx])
        speed_distinct_storms = int(self._data[f"{prefix}speed_distinct_storms"][lat_idx, lon_idx])
        speed_segments = int(self._data[f"{prefix}speed_segment_count"][lat_idx, lon_idx])

        spd_hist_hrs_arr = self._data[f"{prefix}speed_histogram_hours"][lat_idx, lon_idx]
        spd_hist_pmf_arr = self._data[f"{prefix}speed_histogram_pmf"][lat_idx, lon_idx]
        spd_hist_hrs = {b: float(spd_hist_hrs_arr[i]) for i, b in enumerate(SPEED_BINS)}

        if storm_hours > 0:
            spd_hist_pmf = {b: float(spd_hist_pmf_arr[i]) for i, b in enumerate(SPEED_BINS)}
            mean_spd = float(self._data[f"{prefix}speed_mean_kt"][lat_idx, lon_idx])
            q25 = float(self._data[f"{prefix}speed_q25_kt"][lat_idx, lon_idx])
            median = float(self._data[f"{prefix}speed_median_kt"][lat_idx, lon_idx])
            q75 = float(self._data[f"{prefix}speed_q75_kt"][lat_idx, lon_idx])
            iqr = float(self._data[f"{prefix}speed_iqr_kt"][lat_idx, lon_idx])
            motion_available = True
        else:
            spd_hist_pmf = {b: None for b in SPEED_BINS}
            mean_spd = None
            q25 = None
            median = None
            q75 = None
            iqr = None
            motion_available = False

        speed_stats = SpeedStatistics(
            distinct_storms=speed_distinct_storms,
            contributing_segments=speed_segments,
            total_storm_hours=storm_hours,
            histogram_hours=spd_hist_hrs,
            histogram_pmf=spd_hist_pmf,
            mean_kt=mean_spd,
            q25_kt=q25,
            median_kt=median,
            q75_kt=q75,
            iqr_kt=iqr,
        )

        # Heading Group
        hdg_hours = float(self._data[f"{prefix}heading_storm_hours"][lat_idx, lon_idx])
        hdg_segments = int(self._data[f"{prefix}heading_segment_count"][lat_idx, lon_idx])

        hdg_hist_hrs_arr = self._data[f"{prefix}heading_histogram_hours"][lat_idx, lon_idx]
        hdg_hist_pmf_arr = self._data[f"{prefix}heading_histogram_pmf"][lat_idx, lon_idx]
        hdg_hist_hrs = {s: float(hdg_hist_hrs_arr[i]) for i, s in enumerate(COMPASS_SECTORS)}

        if hdg_hours > 0:
            hdg_hist_pmf = {s: float(hdg_hist_pmf_arr[i]) for i, s in enumerate(COMPASS_SECTORS)}
            mean_hdg_raw = float(self._data[f"{prefix}heading_mean_deg"][lat_idx, lon_idx])
            mean_hdg = mean_hdg_raw if not math.isnan(mean_hdg_raw) else None
            resultant = float(self._data[f"{prefix}heading_resultant_length"][lat_idx, lon_idx])
            arc50_start = float(self._data[f"{prefix}heading_arc50_start_deg"][lat_idx, lon_idx])
            arc50_width = float(self._data[f"{prefix}heading_arc50_width_deg"][lat_idx, lon_idx])
            arc50 = HeadingArc(start_deg=arc50_start, width_deg=arc50_width) if not math.isnan(arc50_start) else None
        else:
            hdg_hist_pmf = {s: None for s in COMPASS_SECTORS}
            mean_hdg = None
            resultant = None
            arc50 = None

        heading_stats = HeadingStatistics(
            valid_storm_hours=hdg_hours,
            contributing_segments=hdg_segments,
            sector_histogram_hours=hdg_hist_hrs,
            sector_histogram_pmf=hdg_hist_pmf,
            mean_deg=mean_hdg,
            resultant_length=resultant,
            arc50=arc50,
        )

        motion_stats = MotionStatistics(
            available=motion_available,
            speed=speed_stats,
            heading=heading_stats,
        )

        return CellClimatology(
            cell=cell_bounds,
            basin=canonical_basin,
            requested_window=window,
            source_coverage=source_cov,
            intensity=intensity_stats,
            motion=motion_stats,
        )

    def _empty_response(
        self,
        cell: CellBounds,
        basin: str,
        window: str,
        source_cov: SourceCoverage,
    ) -> CellClimatology:
        """Construct an explicit null/unavailable response for unrecorded or pre-coverage windows."""
        intensity = IntensityStatistics(
            available=False,
            storm_count=0,
            exact_counts={cat: 0 for cat in CATEGORIES},
            pmf={cat: None for cat in CATEGORIES},
            exceedance={cat: None for cat in CATEGORIES},
            mean_category_score=None,
            mean_peak_wind_kt=None,
        )
        speed = SpeedStatistics(
            distinct_storms=0,
            contributing_segments=0,
            total_storm_hours=0.0,
            histogram_hours={b: 0.0 for b in SPEED_BINS},
            histogram_pmf={b: None for b in SPEED_BINS},
            mean_kt=None,
            q25_kt=None,
            median_kt=None,
            q75_kt=None,
            iqr_kt=None,
        )
        heading = HeadingStatistics(
            valid_storm_hours=0.0,
            contributing_segments=0,
            sector_histogram_hours={s: 0.0 for s in COMPASS_SECTORS},
            sector_histogram_pmf={s: None for s in COMPASS_SECTORS},
            mean_deg=None,
            resultant_length=None,
            arc50=None,
        )
        motion = MotionStatistics(
            available=False,
            speed=speed,
            heading=heading,
        )
        return CellClimatology(
            cell=cell,
            basin=basin,
            requested_window=window,
            source_coverage=source_cov,
            intensity=intensity,
            motion=motion,
        )

    def get_grid_layer(
        self,
        basin: str = "atlantic",
        window: str = "since_1966",
        metric: str = "storm_count",
    ) -> np.ndarray:
        """
        Extract a 2D numpy array of shape (70, 150) for map rendering.
        Supported metrics:
        - storm_count
        - mean_peak_wind
        - mean_category_score
        - exceedance_C1, exceedance_C3, exceedance_C5
        - pmf_HU, pmf_TS, pmf_TD
        - speed_mean
        - speed_q50 (median)
        - storm_hours
        - heading_mean
        - heading_resultant
        """
        canonical_basin = canonicalize_basin(basin)
        canonical_win = canonicalize_window(window)
        prefix = f"{canonical_basin}__{canonical_win}__"

        if metric == "storm_count":
            return self._data.get(f"{prefix}intensity_storm_count", np.zeros((70, 150), dtype=np.int32))
        elif metric == "mean_peak_wind":
            return self._data.get(f"{prefix}intensity_mean_peak_wind", np.full((70, 150), np.nan, dtype=np.float32))
        elif metric == "mean_category_score":
            return self._data.get(f"{prefix}intensity_mean_score", np.full((70, 150), np.nan, dtype=np.float32))
        elif metric.startswith("exceedance_"):
            cat = metric.split("_")[1].upper()
            cat_idx = CATEGORIES.index(cat)
            arr = self._data.get(f"{prefix}intensity_exceedance")
            return arr[:, :, cat_idx] if arr is not None else np.full((70, 150), np.nan, dtype=np.float32)
        elif metric.startswith("pmf_"):
            cat = metric.split("_")[1].upper()
            cat_idx = CATEGORIES.index(cat)
            arr = self._data.get(f"{prefix}intensity_pmf")
            return arr[:, :, cat_idx] if arr is not None else np.full((70, 150), np.nan, dtype=np.float32)
        elif metric in ("speed_mean", "mean_speed"):
            return self._data.get(f"{prefix}speed_mean_kt", np.full((70, 150), np.nan, dtype=np.float32))
        elif metric in ("speed_q50", "speed_median"):
            return self._data.get(f"{prefix}speed_median_kt", np.full((70, 150), np.nan, dtype=np.float32))
        elif metric == "storm_hours":
            return self._data.get(f"{prefix}speed_storm_hours", np.zeros((70, 150), dtype=np.float32))
        elif metric in ("heading_mean", "mean_heading"):
            return self._data.get(f"{prefix}heading_mean_deg", np.full((70, 150), np.nan, dtype=np.float32))
        elif metric in ("heading_resultant", "resultant_length"):
            return self._data.get(f"{prefix}heading_resultant_length", np.full((70, 150), np.nan, dtype=np.float32))
        else:
            key = f"{prefix}{metric}"
            if key in self._data:
                return self._data[key]
            raise ValueError(f"Unknown metric '{metric}'.")


# Singleton instance support
_DEFAULT_CLIMATOLOGY: Optional[Climatology] = None


def get_default_climatology() -> Climatology:
    """Retrieve or initialize the default Climatology instance."""
    global _DEFAULT_CLIMATOLOGY
    if _DEFAULT_CLIMATOLOGY is None:
        _DEFAULT_CLIMATOLOGY = Climatology()
    return _DEFAULT_CLIMATOLOGY


def lookup(
    lat: float,
    lon: float,
    basin: str = "atlantic",
    window: str = "since_1966",
) -> CellClimatology:
    """Module-level entry point matching the exact user lookup contract."""
    return get_default_climatology().lookup(lat=lat, lon=lon, basin=basin, window=window)


def get_grid_layer(
    basin: str = "atlantic",
    window: str = "since_1966",
    metric: str = "storm_count",
) -> np.ndarray:
    """Module-level entry point for bulk 2D array retrieval."""
    return get_default_climatology().get_grid_layer(basin=basin, window=window, metric=metric)
