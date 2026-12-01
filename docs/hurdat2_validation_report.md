# HURDAT2 North Atlantic Standardization Validation Report

- **Validation Date**: 2026-11-16 17:34:34 UTC
- **Raw Baseline File**: `data/raw/hurdat2/hurdat2-1851-2025-092326.txt`
  - Size: 7,071,568 bytes | SHA-256: `75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4`
- **Standardized Storms Dataset**: `data/processed/north_atlantic/hurdat2/storms.parquet`
  - Size: 49,571 bytes | SHA-256: `36ba9cd1815fa800b3016a25785eca0a395bcc661aa2c4b8cf4b17ab46d57304`
- **Standardized Observations Dataset**: `data/processed/north_atlantic/hurdat2/observations.parquet`
  - Size: 740,010 bytes | SHA-256: `c2548afbb6e89a6b9bf49aa6561531b09bbf76cdf9ae402c4c636a05ef0a2ca8`
- **Overall Result**: **PASSED (7/7 Invariants)**

## 1. Test Invariants Summary

| Check                                  | Expected                                                                   | Observed                                                | Status   |
|----------------------------------------|----------------------------------------------------------------------------|---------------------------------------------------------|----------|
| 1. Foreign Key Integrity               | 0 orphaned observations (all storm_ids exist in storms.parquet)            | Orphaned storm IDs: 0                                   | PASSED   |
| 2. Observation Count Concordance       | All 1988 storms match raw header counts                                    | Mismatches: 0 (calc vs header), 0 (header vs raw)       | PASSED   |
| 3. Completeness (Zero Dropped Records) | Storms: 1,988, Obs: 55,524                                                 | Storms: 1,988, Obs: 55,524                              | PASSED   |
| 4. Primary Key Uniqueness              | 0 duplicate (storm_id, timestamp) records                                  | Duplicate records: 0                                    | PASSED   |
| 5. Missing Value Sentinel Integrity    | Zero sentinels (-99/-999); Nulls match raw: Wind 32, Pres 30331            | Sentinels < 0: 0; Wind nulls: 32, Pres nulls: 30,331    | PASSED   |
| 6. Storm-Level Max Wind Accuracy       | 0 intensity calculation mismatches across all storms                       | Mismatches: 0                                           | PASSED   |
| 7. Physical Measurement Bounds & Units | Lat [-90, 90], Lon [-180, 180], Wind >= 10 kt, Pres [850, 1050] mb, UTC tz | Lat: True, Lon: True, Wind: True, Pres: True, UTC: True | PASSED   |

## 2. Dataset Overview

| Metric                        | Value                     |
|-------------------------------|---------------------------|
| Temporal Span                 | 1851 – 2025 (1851–2025)   |
| Total Cyclone Seasons         | 175 seasons               |
| Total Unique Storms           | 1,988 unique cyclones     |
| Total Best Track Observations | 55,524 fixes              |
| First Recorded Fix            | 1851-06-25 00:00:00+00:00 |
| Last Recorded Fix             | 2025-11-01 06:00:00+00:00 |
| Peak Lifetime Intensity       | 165 kt (ALLEN 1980)       |
| Lowest Central Pressure       | 882 mb (WILMA 2005)       |
| Missing Wind Observations     | 32 of 55,524 (0.06%)      |
| Missing Pressure Observations | 30,331 of 55,524 (54.63%) |

## 3. Transformations Applied

1. **ASCII Hierarchical Flat-File Normalization**: The raw 2-level hierarchical structure (header line followed by N observation lines) was normalized into two relational tables: `storms.parquet` (1 row per cyclone) and `observations.parquet` (1 row per observation fix) linked by primary key `storm_id`.
2. **UTC ISO Timestamp Synthesis**: Raw date (`YYYYMMDD`) and time (`HHMM`) strings were parsed and converted into timezone-aware `datetime64[us, UTC]` timestamps, accurately handling both standard 6-hourly synoptic fixes (00, 06, 12, 18 UTC) and minute-level asynoptic fixes (e.g. 17:25 UTC landfall).
3. **Hemispheric Coordinate Signing**: Text coordinate format (`28.0N`, `94.8W`) was parsed into signed decimal degrees (`float32`): North and East positive, South and West negative.
4. **Sentinel Missing-Value Cleansing**: The NOAA legacy sentinels `-99` (missing wind speed) and `-999` (missing central pressure, missing wind radii, missing RMW) were converted to true `null` (`NaN`), strictly preventing zero-inflation.
5. **Strict Measurement Units Preservation**: All physical units were preserved exactly per NOAA NHC specifications (wind in knots, pressure in millibars, radii in nautical miles, timestamps in UTC) without statistical scaling or conversion.
6. **Zero Dropped or Interpolated Observations**: All 55,524 raw observation rows and 1,988 raw storms were preserved 100% without synthetic filling or interpolation.
