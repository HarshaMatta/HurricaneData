"""
Climatology Data Adapter for Map Viewer
Extracts 2D grid layers, manages metric catalog metadata, executes point lookups,
and maintains a bounded LRU layer cache.
"""

import collections
import json
import math
import os
from typing import Any, Dict, List, Optional, Tuple
import numpy as np

import climatology
from climatology.lookup import (
    DOMAIN_LAT_MAX,
    DOMAIN_LAT_MIN,
    DOMAIN_LON_MAX,
    DOMAIN_LON_MIN,
    canonicalize_basin,
    canonicalize_window,
)
from climatology.stats import CATEGORIES, COMPASS_SECTORS, SPEED_BINS

# Status codes for cell display
STATUS_VALID = 0            # Populated numeric value
STATUS_VALID_ZERO = 1       # Exact 0 with positive denominator (valid zero)
STATUS_NO_OBSERVATIONS = 2  # Window covered, but 0 observations in cell
STATUS_UNDEFINED = 3        # Observations exist, but statistic is mathematically undefined
STATUS_NO_COVERAGE = 4      # Basin/window has no coverage in dataset

# Metric families and definitions
METRIC_CATALOG = [
    # Intensity Frequency
    {
        "id": "exact_count",
        "family": "intensity_frequency",
        "family_label": "Intensity frequency",
        "display_label": "Exact storm count",
        "unit": "storms",
        "scale_policy": "sequential_auto",
        "denominator": "None (integer count of distinct storms)",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": "category",
        "secondary_options": list(CATEGORIES),
        "default_secondary": "C3",
        "description": "Historical storm count peaking at the exact category in the cell.",
    },
    {
        "id": "exact_probability",
        "family": "intensity_frequency",
        "family_label": "Intensity frequency",
        "display_label": "Exact probability (PMF)",
        "unit": "%",
        "scale_policy": "fixed_0_100",
        "denominator": "Eligible storms with an intensity fix in cell",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": "category",
        "secondary_options": list(CATEGORIES),
        "default_secondary": "C3",
        "description": "Probability of peaking at the exact category, conditional on storm presence.",
    },
    {
        "id": "exceedance_probability",
        "family": "intensity_frequency",
        "family_label": "Intensity frequency",
        "display_label": "At-or-above probability (Exceedance)",
        "unit": "%",
        "scale_policy": "fixed_0_100",
        "denominator": "Eligible storms with an intensity fix in cell",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": "category",
        "secondary_options": list(CATEGORIES),
        "default_secondary": "C3",
        "description": "Probability of reaching or exceeding the specified category conditional on presence.",
    },

    # Intensity Summary
    {
        "id": "storm_count",
        "family": "intensity_summary",
        "family_label": "Intensity summary",
        "display_label": "Eligible storm count",
        "unit": "storms",
        "scale_policy": "sequential_auto",
        "denominator": "None (integer count)",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Count of distinct storms with at least one eligible intensity center fix in cell.",
    },
    {
        "id": "mean_category_score",
        "family": "intensity_summary",
        "family_label": "Intensity summary",
        "display_label": "Mean category score",
        "unit": "score",
        "scale_policy": "diverging_category",
        "denominator": "Eligible storms in cell (TD=-1, TS=0, C1..C5=1..5)",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Zero-centered category score: TS=0, TD=-1, C1 to C5 = +1 to +5.",
    },
    {
        "id": "mean_peak_wind",
        "family": "intensity_summary",
        "family_label": "Intensity summary",
        "display_label": "Mean peak wind",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Eligible storms with an intensity fix in cell",
        "sample_metric": "intensity_storm_count",
        "sample_unit": "storms",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Mean maximum sustained wind speed observed across eligible storms in cell.",
    },

    # Speed Summary
    {
        "id": "speed_mean",
        "family": "speed_summary",
        "family_label": "Speed summary",
        "display_label": "Mean translation speed",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Modeled time in cell (hours)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Duration-weighted mean translation speed of storm centers.",
    },
    {
        "id": "speed_q25",
        "family": "speed_summary",
        "family_label": "Speed summary",
        "display_label": "Speed 25th percentile (Q25)",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Modeled time in cell (hours)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "25th percentile translation speed weighted by segment duration.",
    },
    {
        "id": "speed_median",
        "family": "speed_summary",
        "family_label": "Speed summary",
        "display_label": "Median translation speed",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Modeled time in cell (hours)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Median (50th percentile) translation speed weighted by segment duration.",
    },
    {
        "id": "speed_q75",
        "family": "speed_summary",
        "family_label": "Speed summary",
        "display_label": "Speed 75th percentile (Q75)",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Modeled time in cell (hours)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "75th percentile translation speed weighted by segment duration.",
    },
    {
        "id": "speed_iqr",
        "family": "speed_summary",
        "family_label": "Speed summary",
        "display_label": "Speed interquartile range (IQR)",
        "unit": "kt",
        "scale_policy": "sequential_auto",
        "denominator": "Modeled time in cell (hours)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Speed IQR (Q75 - Q25) measuring translation speed variability.",
    },

    # Speed Distribution
    {
        "id": "speed_bin_hours",
        "family": "speed_distribution",
        "family_label": "Speed distribution",
        "display_label": "Hours in speed bin",
        "unit": "hours",
        "scale_policy": "sequential_auto",
        "denominator": "None (modeled duration in bin)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": "speed_bin",
        "secondary_options": list(SPEED_BINS),
        "default_secondary": "10-15",
        "description": "Total storm center duration in specific speed interval.",
    },
    {
        "id": "speed_bin_share",
        "family": "speed_distribution",
        "family_label": "Speed distribution",
        "display_label": "Share of speed hours",
        "unit": "%",
        "scale_policy": "fixed_0_100",
        "denominator": "Total speed storm-hours in cell",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": "speed_bin",
        "secondary_options": list(SPEED_BINS),
        "default_secondary": "10-15",
        "description": "Percentage of total translation duration spent in speed bin.",
    },

    # Motion Sample
    {
        "id": "speed_distinct_storms",
        "family": "motion_sample",
        "family_label": "Motion sample",
        "display_label": "Distinct motion storms",
        "unit": "storms",
        "scale_policy": "sequential_auto",
        "denominator": "None (distinct storm count)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Distinct storms contributing motion or translation segments in cell.",
    },
    {
        "id": "speed_segments",
        "family": "motion_sample",
        "family_label": "Motion sample",
        "display_label": "Contributing motion segments",
        "unit": "segments",
        "scale_policy": "sequential_auto",
        "denominator": "None (segment count)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Total interpolated or direct track pieces clipped to this cell.",
    },
    {
        "id": "speed_storm_hours",
        "family": "motion_sample",
        "family_label": "Motion sample",
        "display_label": "Total storm-hours",
        "unit": "hours",
        "scale_policy": "sequential_auto",
        "denominator": "None (accumulated duration)",
        "sample_metric": "speed_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Total storm center residence time inside cell bounds.",
    },

    # Heading Summary
    {
        "id": "heading_mean",
        "family": "heading_summary",
        "family_label": "Heading summary",
        "display_label": "Circular mean heading",
        "unit": "deg",
        "scale_policy": "cyclic_360",
        "denominator": "Valid heading storm-hours in cell",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Weighted circular mean direction of storm translation (0°=N, 90°=E).",
    },
    {
        "id": "heading_resultant",
        "family": "heading_summary",
        "family_label": "Heading summary",
        "display_label": "Resultant length",
        "unit": "dimensionless",
        "scale_policy": "fixed_0_1",
        "denominator": "Directional concentration R/sum(w) [0=isotropic, 1=unidirectional]",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Mean resultant vector length indicating directional consistency.",
    },
    {
        "id": "heading_arc50_width",
        "family": "heading_summary",
        "family_label": "Heading summary",
        "display_label": "50% arc width",
        "unit": "deg",
        "scale_policy": "linear_arc_width",
        "denominator": "Shortest closed clockwise arc containing ≥50% heading weight",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Angular span of the shortest 50% translation direction arc.",
    },

    # Heading Distribution
    {
        "id": "heading_sector_hours",
        "family": "heading_distribution",
        "family_label": "Heading distribution",
        "display_label": "Hours in compass sector",
        "unit": "hours",
        "scale_policy": "sequential_auto",
        "denominator": "None (modeled duration in sector)",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": "compass_sector",
        "secondary_options": list(COMPASS_SECTORS),
        "default_secondary": "N",
        "description": "Total motion hours oriented in the 45° compass sector.",
    },
    {
        "id": "heading_sector_share",
        "family": "heading_distribution",
        "family_label": "Heading distribution",
        "display_label": "Share of heading hours",
        "unit": "%",
        "scale_policy": "fixed_0_100",
        "denominator": "Valid heading storm-hours in cell",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": "compass_sector",
        "secondary_options": list(COMPASS_SECTORS),
        "default_secondary": "N",
        "description": "Percentage of directional motion hours oriented in compass sector.",
    },

    # Heading Sample
    {
        "id": "heading_storm_hours",
        "family": "heading_sample",
        "family_label": "Heading sample",
        "display_label": "Valid heading storm-hours",
        "unit": "hours",
        "scale_policy": "sequential_auto",
        "denominator": "None (non-stationary motion hours)",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Storm-hours with non-zero translation speed eligible for heading calculation.",
    },
    {
        "id": "heading_segments",
        "family": "heading_sample",
        "family_label": "Heading sample",
        "display_label": "Contributing heading segments",
        "unit": "segments",
        "scale_policy": "sequential_auto",
        "denominator": "None (segment count)",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Segments with non-zero displacement contributing to heading stats.",
    },

    # Heading Arc Endpoints
    {
        "id": "heading_arc50_start",
        "family": "heading_arc",
        "family_label": "Heading arc endpoints",
        "display_label": "Start bearing (50% arc)",
        "unit": "deg",
        "scale_policy": "cyclic_360",
        "denominator": "Shortest 50% arc start bearing",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Clockwise start azimuth of the shortest 50% heading arc.",
    },
    {
        "id": "heading_arc50_end",
        "family": "heading_arc",
        "family_label": "Heading arc endpoints",
        "display_label": "End bearing (50% arc)",
        "unit": "deg",
        "scale_policy": "cyclic_360",
        "denominator": "(start + width) mod 360",
        "sample_metric": "heading_storm_hours",
        "sample_unit": "hours",
        "secondary_selector": None,
        "secondary_options": [],
        "default_secondary": None,
        "description": "Clockwise end azimuth of the shortest 50% heading arc.",
    },
]

METRIC_MAP = {m["id"]: m for m in METRIC_CATALOG}


class ClimatologyAdapter:
    """
    Data adapter wrapping Climatology engine for high-performance map layer extraction,
    status mask construction, and metadata delivery.
    """

    def __init__(self, clim: Optional[climatology.Climatology] = None, cache_size: int = 64):
        self.clim = clim or climatology.get_default_climatology()
        self.cache_size = cache_size
        self._layer_cache: collections.OrderedDict = collections.OrderedDict()
        self.version = self.clim.manifest.get("version", "v1")

    def get_catalog(self) -> Dict[str, Any]:
        """Return complete catalog metadata for UI menus and layer controls."""
        manifest = self.clim.manifest
        basins = manifest.get("basins", {})
        windows = manifest.get("windows", {})

        # Compute coverage availability matrix
        availability: Dict[str, Dict[str, bool]] = {}
        for basin in basins:
            availability[basin] = {}
            for win in windows:
                key = f"{basin}__{win}__intensity_storm_count"
                availability[basin][win] = key in self.clim._data

        return {
            "version": self.version,
            "dataset_name": manifest.get("dataset_name", "North American HURDAT2 Climatology"),
            "grid": {
                "lat_min": DOMAIN_LAT_MIN,
                "lat_max": DOMAIN_LAT_MAX,
                "lon_min": DOMAIN_LON_MIN,
                "lon_max": DOMAIN_LON_MAX,
                "lat_step": 1.0,
                "lon_step": 1.0,
                "n_lat": DOMAIN_LAT_MAX - DOMAIN_LAT_MIN,
                "n_lon": DOMAIN_LON_MAX - DOMAIN_LON_MIN,
            },
            "basins": basins,
            "windows": windows,
            "availability": availability,
            "metrics": METRIC_CATALOG,
            "categories": list(CATEGORIES),
            "speed_bins": list(SPEED_BINS),
            "compass_sectors": list(COMPASS_SECTORS),
        }

    def get_layer(
        self,
        basin: str,
        window: str,
        metric_id: str,
        secondary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Extract active 2D grid layer, status mask, and sample support array.
        Returns serialized dict ready for frontend rendering.
        """
        canonical_basin = canonicalize_basin(basin)
        canonical_win = canonicalize_window(window)

        if metric_id not in METRIC_MAP:
            raise ValueError(f"Unknown metric ID: '{metric_id}'.")

        metric_def = METRIC_MAP[metric_id]
        sec = secondary or metric_def.get("default_secondary")

        # Cache key
        cache_key = (self.version, canonical_basin, canonical_win, metric_id, sec)
        if cache_key in self._layer_cache:
            # Move to end (MRU)
            self._layer_cache.move_to_end(cache_key)
            return self._layer_cache[cache_key]

        # Extract layer
        layer_result = self._extract_layer(canonical_basin, canonical_win, metric_def, sec)

        # Store in bounded cache
        if len(self._layer_cache) >= self.cache_size:
            self._layer_cache.popitem(last=False)  # Evict oldest (LRU)
        self._layer_cache[cache_key] = layer_result

        return layer_result

    def _extract_layer(
        self,
        basin: str,
        window: str,
        metric_def: Dict[str, Any],
        secondary: Optional[str],
    ) -> Dict[str, Any]:
        metric_id = metric_def["id"]
        prefix = f"{basin}__{window}__"
        count_key = f"{prefix}intensity_storm_count"

        shape = (70, 150)
        n_cells = shape[0] * shape[1]

        # Coverage check
        basin_meta = self.clim.manifest.get("basins", {}).get(basin, {})
        win_meta = self.clim.manifest.get("windows", {}).get(window, {})
        cov_start = basin_meta.get("coverage_start", 1851 if basin == "atlantic" else 1949)
        cov_end = basin_meta.get("coverage_end", 2025)
        req_start = win_meta.get("start_year", 1966)
        req_end = win_meta.get("end_year", 2025)
        era_label = win_meta.get("era_labels", {}).get(basin, win_meta.get("label", None))

        eff_start = max(cov_start, req_start)
        eff_end = min(cov_end, req_end)
        has_coverage = (count_key in self.clim._data) and (eff_start <= eff_end)

        effective_coverage = {
            "basin": basin,
            "basin_coverage_start": cov_start,
            "basin_coverage_end": cov_end,
            "requested_window": window,
            "effective_start_year": eff_start,
            "effective_end_year": eff_end,
            "era_label": era_label,
            "covered": has_coverage,
        }

        if not has_coverage:
            # Entire window is unrecorded or pre-coverage
            return {
                "basin": basin,
                "window": window,
                "metric_id": metric_id,
                "secondary": secondary,
                "unit": metric_def["unit"],
                "scale_policy": metric_def["scale_policy"],
                "effective_coverage": effective_coverage,
                "values": [None] * n_cells,
                "status": [STATUS_NO_COVERAGE] * n_cells,
                "sample_values": [0] * n_cells,
                "sample_metric": metric_def["sample_metric"],
                "sample_unit": metric_def["sample_unit"],
                "min_val": None,
                "max_val": None,
                "valid_count": 0,
            }

        # Retrieve supporting sample array
        storm_count_arr = self.clim._data[count_key]
        speed_hours_arr = self.clim._data[f"{prefix}speed_storm_hours"]
        hdg_hours_arr = self.clim._data[f"{prefix}heading_storm_hours"]

        sample_name = metric_def["sample_metric"]
        if sample_name == "intensity_storm_count":
            sample_arr = storm_count_arr
        elif sample_name == "speed_storm_hours":
            sample_arr = speed_hours_arr
        elif sample_name == "heading_storm_hours":
            sample_arr = hdg_hours_arr
        else:
            sample_arr = storm_count_arr

        # Extract values array based on metric_id
        if metric_id == "exact_count":
            cat_idx = CATEGORIES.index(secondary) if secondary in CATEGORIES else 0
            val_arr = self.clim._data[f"{prefix}intensity_counts"][:, :, cat_idx].astype(np.float32)
        elif metric_id == "exact_probability":
            cat_idx = CATEGORIES.index(secondary) if secondary in CATEGORIES else 0
            # PMF stored as 0-1, convert to %
            val_arr = self.clim._data[f"{prefix}intensity_pmf"][:, :, cat_idx] * 100.0
        elif metric_id == "exceedance_probability":
            cat_idx = CATEGORIES.index(secondary) if secondary in CATEGORIES else 0
            # Exceedance stored as 0-1, convert to %
            val_arr = self.clim._data[f"{prefix}intensity_exceedance"][:, :, cat_idx] * 100.0
        elif metric_id == "storm_count":
            val_arr = storm_count_arr.astype(np.float32)
        elif metric_id == "mean_category_score":
            val_arr = self.clim._data[f"{prefix}intensity_mean_score"]
        elif metric_id == "mean_peak_wind":
            val_arr = self.clim._data[f"{prefix}intensity_mean_peak_wind"]
        elif metric_id == "speed_mean":
            val_arr = self.clim._data[f"{prefix}speed_mean_kt"]
        elif metric_id == "speed_q25":
            val_arr = self.clim._data[f"{prefix}speed_q25_kt"]
        elif metric_id == "speed_median":
            val_arr = self.clim._data[f"{prefix}speed_median_kt"]
        elif metric_id == "speed_q75":
            val_arr = self.clim._data[f"{prefix}speed_q75_kt"]
        elif metric_id == "speed_iqr":
            val_arr = self.clim._data[f"{prefix}speed_iqr_kt"]
        elif metric_id == "speed_bin_hours":
            bin_idx = SPEED_BINS.index(secondary) if secondary in SPEED_BINS else 0
            val_arr = self.clim._data[f"{prefix}speed_histogram_hours"][:, :, bin_idx]
        elif metric_id == "speed_bin_share":
            bin_idx = SPEED_BINS.index(secondary) if secondary in SPEED_BINS else 0
            val_arr = self.clim._data[f"{prefix}speed_histogram_pmf"][:, :, bin_idx] * 100.0
        elif metric_id == "speed_distinct_storms":
            val_arr = self.clim._data[f"{prefix}speed_distinct_storms"].astype(np.float32)
        elif metric_id == "speed_segments":
            val_arr = self.clim._data[f"{prefix}speed_segment_count"].astype(np.float32)
        elif metric_id == "speed_storm_hours":
            val_arr = speed_hours_arr
        elif metric_id == "heading_mean":
            val_arr = self.clim._data[f"{prefix}heading_mean_deg"]
        elif metric_id == "heading_resultant":
            val_arr = self.clim._data[f"{prefix}heading_resultant_length"]
        elif metric_id == "heading_arc50_width":
            val_arr = self.clim._data[f"{prefix}heading_arc50_width_deg"]
        elif metric_id == "heading_sector_hours":
            sec_idx = COMPASS_SECTORS.index(secondary) if secondary in COMPASS_SECTORS else 0
            val_arr = self.clim._data[f"{prefix}heading_histogram_hours"][:, :, sec_idx]
        elif metric_id == "heading_sector_share":
            sec_idx = COMPASS_SECTORS.index(secondary) if secondary in COMPASS_SECTORS else 0
            val_arr = self.clim._data[f"{prefix}heading_histogram_pmf"][:, :, sec_idx] * 100.0
        elif metric_id == "heading_storm_hours":
            val_arr = hdg_hours_arr
        elif metric_id == "heading_segments":
            val_arr = self.clim._data[f"{prefix}heading_segment_count"].astype(np.float32)
        elif metric_id == "heading_arc50_start":
            val_arr = self.clim._data[f"{prefix}heading_arc50_start_deg"]
        elif metric_id == "heading_arc50_end":
            start_arr = self.clim._data[f"{prefix}heading_arc50_start_deg"]
            width_arr = self.clim._data[f"{prefix}heading_arc50_width_deg"]
            val_arr = np.mod(start_arr + width_arr, 360.0)
            # Preserve NaN where start was NaN
            val_arr[np.isnan(start_arr)] = np.nan
        else:
            val_arr = np.full(shape, np.nan, dtype=np.float32)

        # Build status array and sanitized value list
        # Status semantics:
        # - Samples themselves (storm_count, distinct_storms, segments, storm_hours):
        #   0 is a valid zero count.
        # - Conditional metrics:
        #   If sample == 0: NO_OBSERVATIONS
        #   If sample > 0:
        #     If is_nan: UNDEFINED (e.g. vector cancellation)
        #     If value == 0.0: VALID_ZERO
        #     Else: VALID
        status_arr = np.zeros(shape, dtype=np.int8)

        is_pure_sample_count = metric_id in (
            "storm_count",
            "exact_count",
            "speed_distinct_storms",
            "speed_segments",
            "speed_storm_hours",
            "speed_bin_hours",
            "heading_storm_hours",
            "heading_segments",
            "heading_sector_hours",
        )

        flat_vals = val_arr.flatten()
        flat_samples = sample_arr.flatten()
        flat_status = np.zeros(n_cells, dtype=np.int8)
        cleaned_vals: List[Optional[float]] = [None] * n_cells
        valid_floats: List[float] = []

        for i in range(n_cells):
            v = float(flat_vals[i])
            s = float(flat_samples[i])

            if is_pure_sample_count:
                # Sample counts in covered periods: 0 is valid zero, >0 is valid
                if v == 0.0:
                    flat_status[i] = STATUS_VALID_ZERO
                    cleaned_vals[i] = 0.0
                    valid_floats.append(0.0)
                else:
                    flat_status[i] = STATUS_VALID
                    cleaned_vals[i] = v
                    valid_floats.append(v)
            else:
                # Conditional metric
                if s == 0.0 or math.isnan(s):
                    flat_status[i] = STATUS_NO_OBSERVATIONS
                    cleaned_vals[i] = None
                elif math.isnan(v):
                    flat_status[i] = STATUS_UNDEFINED
                    cleaned_vals[i] = None
                elif v == 0.0:
                    flat_status[i] = STATUS_VALID_ZERO
                    cleaned_vals[i] = 0.0
                    valid_floats.append(0.0)
                else:
                    flat_status[i] = STATUS_VALID
                    cleaned_vals[i] = v
                    valid_floats.append(v)

        min_val = float(np.min(valid_floats)) if valid_floats else None
        max_val = float(np.max(valid_floats)) if valid_floats else None

        # Clean sample values
        cleaned_samples = [
            round(float(s), 2) if not math.isnan(s) else 0.0
            for s in flat_samples
        ]

        return {
            "basin": basin,
            "window": window,
            "metric_id": metric_id,
            "secondary": secondary,
            "unit": metric_def["unit"],
            "scale_policy": metric_def["scale_policy"],
            "effective_coverage": effective_coverage,
            "values": cleaned_vals,
            "status": flat_status.tolist(),
            "sample_values": cleaned_samples,
            "sample_metric": metric_def["sample_metric"],
            "sample_unit": metric_def["sample_unit"],
            "min_val": min_val,
            "max_val": max_val,
            "valid_count": len(valid_floats),
        }

    def get_cell(
        self,
        lat: float,
        lon: float,
        basin: str,
        window: str,
    ) -> Dict[str, Any]:
        """
        Query point statistics for exact cell containing (lat, lon).
        Returns fully serialized dictionary with Python query snippet.
        """
        if not math.isfinite(lat):
            raise ValueError(f"Non-finite latitude: {lat}")
        if not math.isfinite(lon):
            raise ValueError(f"Non-finite longitude: {lon}")

        # Half-open domain boundary verification: [DOMAIN_LAT_MIN, DOMAIN_LAT_MAX)
        if lat < DOMAIN_LAT_MIN or lat >= DOMAIN_LAT_MAX:
            if lat == DOMAIN_LAT_MAX:
                raise ValueError(
                    f"Latitude {lat}°N is on the excluded upper domain boundary [{DOMAIN_LAT_MIN}, {DOMAIN_LAT_MAX}°N). "
                    f"Grid cells are lower-inclusive and upper-exclusive [lat, lat+1). Use lat < {DOMAIN_LAT_MAX}."
                )
            raise ValueError(
                f"Latitude {lat}°N is outside analysis domain [{DOMAIN_LAT_MIN}, {DOMAIN_LAT_MAX}°N)."
            )

        lon_norm = climatology.geometry.normalize_lon(lon)
        if lon_norm < DOMAIN_LON_MIN or lon_norm >= DOMAIN_LON_MAX:
            if lon_norm == DOMAIN_LON_MAX or lon == DOMAIN_LON_MAX:
                raise ValueError(
                    f"Longitude {lon}°W is on the excluded upper domain boundary [{DOMAIN_LON_MIN}, {DOMAIN_LON_MAX}°W). "
                    f"Grid cells are lower-inclusive and upper-exclusive [lon, lon+1). Use lon < {DOMAIN_LON_MAX}."
                )
            raise ValueError(
                f"Longitude {lon}°W (normalized {lon_norm}) is outside analysis domain [{DOMAIN_LON_MIN}, {DOMAIN_LON_MAX}°W)."
            )

        canonical_b = canonicalize_basin(basin)
        canonical_w = canonicalize_window(window)

        # Lookup from climatology
        cell_result = self.clim.lookup(lat=lat, lon=lon, basin=canonical_b, window=canonical_w)

        # Center coordinates for reproducible snippet
        center_lat = (cell_result.cell.lat_min + cell_result.cell.lat_max) / 2.0
        center_lon = (cell_result.cell.lon_min + cell_result.cell.lon_max) / 2.0

        # Construct reproducible Python query snippet
        python_snippet = (
            f"import climatology\n\n"
            f"# Query HURDAT2 climatology for cell [{cell_result.cell.lat_min:.1f}°, {cell_result.cell.lat_max:.1f}°N) × [{cell_result.cell.lon_min:.1f}°, {cell_result.cell.lon_max:.1f}°W)\n"
            f"stats = climatology.lookup(\n"
            f"    lat={center_lat:.4f},\n"
            f"    lon={center_lon:.4f},\n"
            f"    basin=\"{canonical_b}\",\n"
            f"    window=\"{canonical_w}\",\n"
            f")\n"
            f"print(stats)\n"
        )

        # Heading arc50 end degree
        arc50_dict = None
        if cell_result.motion.heading.arc50 is not None:
            start_deg = cell_result.motion.heading.arc50.start_deg
            width_deg = cell_result.motion.heading.arc50.width_deg
            end_deg = (start_deg + width_deg) % 360.0
            arc50_dict = {
                "start_deg": round(start_deg, 2),
                "width_deg": round(width_deg, 2),
                "end_deg": round(end_deg, 2),
            }

        # Serializable dict
        return {
            "cell": {
                "lat_min": cell_result.cell.lat_min,
                "lat_max": cell_result.cell.lat_max,
                "lon_min": cell_result.cell.lon_min,
                "lon_max": cell_result.cell.lon_max,
                "center_lat": center_lat,
                "center_lon": center_lon,
                "label": str(cell_result.cell),
            },
            "basin": cell_result.basin,
            "requested_window": cell_result.requested_window,
            "source_coverage": {
                "basin": cell_result.source_coverage.basin,
                "basin_coverage_start": cell_result.source_coverage.basin_coverage_start,
                "basin_coverage_end": cell_result.source_coverage.basin_coverage_end,
                "requested_window": cell_result.source_coverage.requested_window,
                "effective_start_year": cell_result.source_coverage.effective_start_year,
                "effective_end_year": cell_result.source_coverage.effective_end_year,
                "era_label": cell_result.source_coverage.era_label,
            },
            "intensity": {
                "available": cell_result.intensity.available,
                "storm_count": cell_result.intensity.storm_count,
                "exact_counts": cell_result.intensity.exact_counts,
                "pmf": cell_result.intensity.pmf,
                "exceedance": cell_result.intensity.exceedance,
                "mean_category_score": cell_result.intensity.mean_category_score,
                "mean_peak_wind_kt": cell_result.intensity.mean_peak_wind_kt,
            },
            "motion": {
                "available": cell_result.motion.available,
                "speed": {
                    "distinct_storms": cell_result.motion.speed.distinct_storms,
                    "contributing_segments": cell_result.motion.speed.contributing_segments,
                    "total_storm_hours": round(cell_result.motion.speed.total_storm_hours, 4),
                    "histogram_hours": cell_result.motion.speed.histogram_hours,
                    "histogram_pmf": cell_result.motion.speed.histogram_pmf,
                    "mean_kt": cell_result.motion.speed.mean_kt,
                    "q25_kt": cell_result.motion.speed.q25_kt,
                    "median_kt": cell_result.motion.speed.median_kt,
                    "q75_kt": cell_result.motion.speed.q75_kt,
                    "iqr_kt": cell_result.motion.speed.iqr_kt,
                },
                "heading": {
                    "valid_storm_hours": round(cell_result.motion.heading.valid_storm_hours, 4),
                    "contributing_segments": cell_result.motion.heading.contributing_segments,
                    "sector_histogram_hours": cell_result.motion.heading.sector_histogram_hours,
                    "sector_histogram_pmf": cell_result.motion.heading.sector_histogram_pmf,
                    "mean_deg": cell_result.motion.heading.mean_deg,
                    "resultant_length": cell_result.motion.heading.resultant_length,
                    "arc50": arc50_dict,
                },
            },
            "python_query": python_snippet,
        }


# Singleton adapter
_DEFAULT_ADAPTER: Optional[ClimatologyAdapter] = None


def get_default_adapter() -> ClimatologyAdapter:
    global _DEFAULT_ADAPTER
    if _DEFAULT_ADAPTER is None:
        _DEFAULT_ADAPTER = ClimatologyAdapter()
    return _DEFAULT_ADAPTER
