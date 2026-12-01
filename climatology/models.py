"""
Typed Domain Models for Tropical Cyclone Climatology Lookup Contract
Defines typed dataclasses for cell bounds, source coverage, intensity, speed,
and heading statistics matching the exact specification requirements.
"""

from dataclasses import dataclass, field
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class CellBounds:
    """1° × 1° spatial cell boundaries, lower-inclusive and upper-exclusive."""
    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float

    def __str__(self) -> str:
        return f"[{self.lat_min:.1f}°, {self.lat_max:.1f}°N) × [{self.lon_min:.1f}°, {self.lon_max:.1f}°W)"


@dataclass(frozen=True)
class SourceCoverage:
    """Historical coverage and era metadata for the requested basin and window."""
    basin: str
    basin_coverage_start: int
    basin_coverage_end: int
    requested_window: str
    effective_start_year: int
    effective_end_year: int
    era_label: Optional[str] = None


@dataclass(frozen=True)
class HeadingArc:
    """Shortest closed clockwise arc containing at least 50% of heading weight."""
    start_deg: float
    width_deg: float

    def __iter__(self):
        yield self.start_deg
        yield self.width_deg

    def __getitem__(self, item):
        if item == 0:
            return self.start_deg
        elif item == 1:
            return self.width_deg
        raise IndexError("HeadingArc has only 2 items (start_deg, width_deg)")

    def __str__(self) -> str:
        return f"HeadingArc(start={self.start_deg:.1f}°, width={self.width_deg:.1f}°)"


@dataclass(frozen=True)
class IntensityStatistics:
    """Intensity distribution and summary statistics conditional on center fixes."""
    available: bool
    storm_count: int
    exact_counts: Dict[str, int]
    pmf: Dict[str, Optional[float]]
    exceedance: Dict[str, Optional[float]]
    mean_category_score: Optional[float]
    mean_peak_wind_kt: Optional[float]


@dataclass(frozen=True)
class SpeedStatistics:
    """Translation speed distribution and summary metrics."""
    distinct_storms: int
    contributing_segments: int
    total_storm_hours: float
    histogram_hours: Dict[str, float]
    histogram_pmf: Dict[str, Optional[float]]
    mean_kt: Optional[float]
    q25_kt: Optional[float]
    median_kt: Optional[float]
    q75_kt: Optional[float]
    iqr_kt: Optional[float]


@dataclass(frozen=True)
class HeadingStatistics:
    """Translation direction circular statistics and compass histogram."""
    valid_storm_hours: float
    contributing_segments: int
    sector_histogram_hours: Dict[str, float]
    sector_histogram_pmf: Dict[str, Optional[float]]
    mean_deg: Optional[float]
    resultant_length: Optional[float]
    arc50: Optional[HeadingArc]


@dataclass(frozen=True)
class MotionStatistics:
    """Combined motion characteristics (speed and heading) with contract aliases."""
    available: bool
    speed: SpeedStatistics
    heading: HeadingStatistics

    @property
    def speed_q25_kt(self) -> Optional[float]:
        return self.speed.q25_kt

    @property
    def speed_q75_kt(self) -> Optional[float]:
        return self.speed.q75_kt

    @property
    def heading_mean_deg(self) -> Optional[float]:
        return self.heading.mean_deg

    @property
    def heading_arc50(self) -> Optional[HeadingArc]:
        return self.heading.arc50


@dataclass(frozen=True)
class CellClimatology:
    """Primary typed climatology lookup response for a single grid cell."""
    cell: CellBounds
    basin: str
    requested_window: str
    source_coverage: SourceCoverage
    intensity: IntensityStatistics
    motion: MotionStatistics
