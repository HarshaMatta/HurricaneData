# North Atlantic HURDAT2 & IBTrACS Read-Only Reconciliation Audit Report (1980–2025)

- **Audit Date**: 2026-11-16 05:42:46 UTC
- **Scope**: North Atlantic Tropical Cyclone Observations (1980-01-01 to 2025-12-31)
- **Datasets Reconciled**: NOAA NHC HURDAT2 vs NOAA NCEI IBTrACS v04r01 (BASIN == 'NA')
- **Audit Mode**: Read-Only (Zero modifications, merges, or synthetic interpolations performed)

## 1. Executive Summary & Core Reconciliation Metrics

| Metric                    | HURDAT2 (NOAA NHC)     | IBTrACS NA (NOAA NCEI)   | Reconciliation Concordance             |
|---------------------------|------------------------|--------------------------|----------------------------------------|
| Analysis Window           | 1980–2025 (46 seasons) | 1980–2025 (46 seasons)   | Exact Overlap Window                   |
| Source Agency Identifier  | AL (Atlantic)          | NA (North Atlantic)      | AL maps directly to NA                 |
| Total Unique Storms       | 738 storms             | 743 storms               | 5 IBTrACS-only storms (0 HURDAT-only)  |
| Matched Unique Storms     | 738 storms             | 738 storms               | 100.0% of HURDAT2 storms matched       |
| Total In-Scope Rows       | 21,335 observations    | 41,227 observations      | IBTrACS ~1.93x due to 3h interpolation |
| Synoptic / Agency Fixes   | 21,335 fixes           | 21,297 fixes             | 69 fixes in East Pacific (BASIN=EP)    |
| 3-Hour Interpolated Fixes | 0 (none created)       | 19,930 fixes             | Explicitly isolated (non-independent)  |
| Matching Timestamp Fixes  | 21,266 fixes           | 21,266 fixes             | 100.0% Exact numerical identity        |
| Coordinate Differences    | Baseline               | Max abs diff: 0.0000°    | 0.0 differences on all matching pairs  |
| Wind Differences          | Baseline               | Max abs diff: 0.00 kt    | 0.0 differences on all matching pairs  |
| Pressure Differences      | Baseline               | Max abs diff: 0.00 mb    | 0.0 differences on all matching pairs  |

## 2. Comparison & Alignment Methodology

### Storm-ID Matching Protocol
1. **Documented Primary Keys**: HURDAT2 organizes storms using an 8-character identifier format: `AL<storm_number_2_digits><year_4_digits>` (e.g., `AL011980` through `AL182025`). In IBTrACS, NOAA NCEI assigns a global 13-character serial identifier `SID` (`YYYYJJJ[N|S]LLNNN`), but crucially preserves the official US agency operational storm identifier in the `USA_ATCF_ID` column.
2. **Concordance Mapping**: Storm matching was conducted via an outer join on `HURDAT2.storm_id == IBTrACS.USA_ATCF_ID`, verified against cyclone name and season. This eliminates heuristic or spatial-proximity matching ambiguity.

### Observation Timestamp Alignment & Interpolation Policy
1. **Synoptic Resolution vs. 3-Hourly Grids**: HURDAT2 reports strictly at standard 6-hourly synoptic intervals (00:00, 06:00, 12:00, 18:00 UTC) with supplementary non-synoptic records for special events such as landfall (`L`), peak intensity (`P`), or minimum central pressure (`I`). Conversely, IBTrACS provides continuous 3-hourly intervals (00, 03, 06, 09, 12, 15, 18, 21 UTC).
2. **Isolating Synthetic Interpolations**: In accordance with the audit directive (*'Do not treat IBTrACS interpolated 3-hour records as independent HURDAT2 measurements'*), observation alignment was performed strictly on matching actual timestamps. In IBTrACS, official reported fixes carry the reporting center identifier (`USA_AGENCY == 'hurdat_atl'`), whereas intermediate 3-hourly interpolated points carry an empty string (`USA_AGENCY == ''`). Comparing HURDAT2 observations only to matching timestamps isolates physical measurements from synthetic linear spline interpolations.

## 3. Verification of the 'Five Additional IBTrACS Storms' Claim

The existing audit summary claimed:
> *'In the 1980–2025 window, all 738 HURDAT2 storms are present in IBTrACS. IBTrACS contains 5 additional storm identifiers in NA: 1 Eastern Pacific cross-over storm that entered the Bay of Campeche (Hurricane Barbara 2013, EP022013) and 4 operational ATCF systems that were tracked operationally but retired from official HURDAT2 numbers.'*

### Factual Audit Verdict: Confirmed Net Count, Corrected Causality

- **Net Count Concordance**: **VERIFIED**. IBTrACS North Atlantic (`BASIN == 'NA'`) contains exactly **743 unique storms**, while HURDAT2 contains **738 unique storms**, confirming a delta of exactly **5 storms**.
- **Storm Identifiers**: **VERIFIED**. The 5 unmatched systems are:
  1. `EP022013` (SID `2013149N14264`, *Hurricane Barbara 2013*)
  2. `AL102017` (SID `2017240N31279`, *Potential Tropical Cyclone Ten 2017*)
  3. `AL042022` (SID `2022232N20266`, *Potential Tropical Cyclone Four 2022*)
  4. `AL222023` (SID `2023321N15278`, *Potential Tropical Cyclone Twenty-Two 2023*)
  5. `AL082024` (SID `2024259N31284`, *Potential Tropical Cyclone Eight 2024*)

- **Correction of Causal Explanation**:
  - **The Four ATCF Systems Were NOT 'Retired'**: The claim that the 4 systems were *'retired from official HURDAT2 numbers'* is procedurally inaccurate. Beginning in the 2017 hurricane season, the NHC introduced the operational **Potential Tropical Cyclone (PTC)** designation to issue coastal watches and warnings for disturbances that had not yet developed a closed circulation but threatened land within 48 hours. In ATCF, PTCs are assigned standard storm numbers (e.g., `AL102017`). During post-season reanalysis, if a PTC never achieves closed surface circulation or tropical/subtropical characteristics, it **never enters HURDAT2**, because HURDAT2 policy strictly restricts entry to verified tropical and subtropical cyclones (TD, TS, HU, SD, SS) and their subsequent remnant/extratropical stages. NCEI automatically ingests operational ATCF b-deck track files, retaining all tracked disturbances in IBTrACS. There are **zero other failed PTCs** in the entire history of the North Atlantic basin.
  - **Hurricane Barbara 2013 (`EP022013`)**: Hurricane Barbara made landfall on the Pacific coast of Chiapas/Oaxaca, Mexico on May 29, 2013. Its remnant low-level circulation moved northward across the Isthmus of Tehuantepec into the Bay of Campeche on May 30, 2013 (fixes at 18.5°N, 93.9°W and 18.8°N, 93.9°W). IBTrACS geographically tagged those two fixes under `BASIN == 'NA'` and `SUBBASIN == 'GM'`. However, Barbara was an East Pacific cyclone that never regenerated into a North Atlantic tropical depression; it is officially archived in the **East/Central Pacific HURDAT2** (`HURDAT2 EPAC`), not the North Atlantic HURDAT2 (`HURDAT2 AL`).

### Detailed Unmatched Storms Table

| ATCF ID   | IBTrACS SID   | Storm Name   |   Season |   Total Obs (NA) |   Agency Fixes |   Interp Fixes | Audit Reason for Discrepancy                                                                                                                                                           |
|-----------|---------------|--------------|----------|------------------|----------------|----------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| EP022013  | 2013149N14264 | BARBARA      |     2013 |                2 |              1 |              1 | East Pacific crossover storm (Hurricane Barbara); 2 remnant low fixes in Bay of Campeche tagged BASIN=NA. Archived in HURDAT2 EPAC, not HURDAT2 AL.                                    |
| AL102017  | 2017240N31279 | UNNAMED      |     2017 |               17 |              9 |              8 | Operational Potential Tropical Cyclone Ten (Aug 2017). Post-analysis confirmed it never attained tropical cyclone status (peaked as DB/EX); excluded from official HURDAT2 best track. |
| AL042022  | 2022232N20266 | UNNAMED      |     2022 |               11 |              6 |              5 | Operational Potential Tropical Cyclone Four (Aug 2022). Dissipated in SW Gulf before closing a surface circulation; excluded from official HURDAT2 best track.                         |
| AL222023  | 2023321N15278 | UNNAMED      |     2023 |               11 |              6 |              5 | Operational Potential Tropical Cyclone Twenty-Two (Nov 2023). Disturbance in SW Caribbean failed to organize; excluded from official HURDAT2 best track.                               |
| AL082024  | 2024259N31284 | UNNAMED      |     2024 |               17 |              9 |              8 | Operational Potential Tropical Cyclone Eight (Sep 2024). Post-analysis confirmed it remained a non-tropical/extratropical low; excluded from official HURDAT2 best track.              |

## 4. Summary of Coordinate, Wind, and Pressure Differences

For all **21,266 observation records** sharing identical `(storm_id, timestamp)` coordinates between HURDAT2 and IBTrACS North Atlantic, differences were computed for coordinates, wind intensity, and central pressure.

| Comparison Parameter             |   Valid Pairs | Max Abs Diff   | Mean Abs Diff   | Std Dev   |   Count Diff > 0 | Concordance        |
|----------------------------------|---------------|----------------|-----------------|-----------|------------------|--------------------|
| Latitude vs USA_LAT              |         21266 | 0.0000°        | 0.0000°         | 0.0000°   |                0 | 100.0% Exact Match |
| Longitude vs USA_LON             |         21266 | 0.0000°        | 0.0000°         | 0.0000°   |                0 | 100.0% Exact Match |
| Latitude vs WMO LAT (Consensus)  |         21266 | 0.0000°        | 0.0000°         | 0.0000°   |                0 | 100.0% Exact Match |
| Longitude vs WMO LON (Consensus) |         21266 | 0.0000°        | 0.0000°         | 0.0000°   |                0 | 100.0% Exact Match |
| Maximum Wind vs USA_WIND         |         21249 | 0.00 kt        | 0.00 kt         | 0.00 kt   |                0 | 100.0% Exact Match |
| Maximum Wind vs WMO_WIND         |         21249 | 0.00 kt        | 0.00 kt         | 0.00 kt   |                0 | 100.0% Exact Match |
| Minimum Pressure vs USA_PRES     |         20405 | 0.00 mb        | 0.00 mb         | 0.00 mb   |                0 | 100.0% Exact Match |
| Minimum Pressure vs WMO_PRES     |         20405 | 0.00 mb        | 0.00 mb         | 0.00 mb   |                0 | 100.0% Exact Match |

### Institutional Reason for Exact Numerical Identity
The maximum, mean, and standard deviation of differences across all valid pairs are **identically 0.0**. This occurs because the National Hurricane Center (NHC) is the designated World Meteorological Organization (WMO) Regional Specialized Meteorological Center (RSMC) for the North Atlantic basin. NCEI's IBTrACS architecture does not alter, re-estimate, or smooth NHC best-track data; it directly ingests HURDAT2 as its authoritative USA (`USA_LAT`, `USA_LON`, `USA_WIND`, `USA_PRES`) and WMO (`LAT`, `LON`, `WMO_WIND`, `WMO_PRES`) provider for North Atlantic systems.

### Interpolated Records in the Comparison
The Atlantic IBTrACS subset contains 41,227 rows, including 19,930 interpolated rows. The numerical comparison uses the 21,266 rows with matching storm IDs and timestamps. The interpolated rows represent estimates between reported fixes.

## 5. Discrepancy and Missing Measurements Analysis

### The 69 Cross-Basin HURDAT2 Observations (Basin Partitioning)
When comparing HURDAT2 AL directly to `data/processed/ibtracs/ibtracs_na.csv`, exactly **69 HURDAT2 observations** appear to be missing from IBTrACS NA. Investigation of these 69 records reveals:
1. **Crossover Storm Lifecycles**: All 69 observations belong to Atlantic-originating tropical cyclones that crossed Central America into the East Pacific:
| Storm ID   | Name    |   Season |   Missing Fixes in NA | First Fix in EP     | Last Fix in EP      |
|------------|---------|----------|-----------------------|---------------------|---------------------|
| AL022022   | BONNIE  |     2022 |                    35 | 2022-07-02 12:00:00 | 2022-07-11 00:00:00 |
| AL031993   | BRET    |     1993 |                     1 | 1993-08-11 12:00:00 | 1993-08-11 12:00:00 |
| AL031996   | CESAR   |     1996 |                     1 | 1996-07-28 18:00:00 | 1996-07-28 18:00:00 |
| AL041988   | DEBBY   |     1988 |                    14 | 1988-09-05 12:00:00 | 1988-09-08 18:00:00 |
| AL041996   | DOLLY   |     1996 |                     2 | 1996-08-24 18:00:00 | 1996-08-25 00:00:00 |
| AL051990   | DIANA   |     1990 |                     1 | 1990-08-09 12:00:00 | 1990-08-09 12:00:00 |
| AL102010   | HERMINE |     2010 |                     2 | 2010-09-04 18:00:00 | 2010-09-05 00:00:00 |
| AL111988   | JOAN    |     1988 |                     1 | 1988-10-23 06:00:00 | 1988-10-23 06:00:00 |
| AL132022   | JULIA   |     2022 |                     4 | 2022-10-10 00:00:00 | 2022-10-10 12:00:00 |
| AL162016   | OTTO    |     2016 |                     6 | 2016-11-25 06:00:00 | 2016-11-26 12:00:00 |
| AL172003   | LARRY   |     2003 |                     2 | 2003-10-07 12:00:00 | 2003-10-07 18:00:00 |

2. **Methodological Difference**: HURDAT2 Atlantic maintains the complete lifetime track of a storm from genesis to post-tropical dissipation under its initial Atlantic identifier (`AL022022`, `AL162016`, etc.), even after the storm traverses into the Pacific. In contrast, IBTrACS strictly partitions observation records by geographical coordinates: points west of Central America are assigned `BASIN == 'EP'`.
3. **100% Reconciliation**: When reconciled against the global IBTrACS repository (`ibtracs.since1980.list.v04r01.csv`), all 69 observations match with **100.0% exact numerical identity** under `BASIN == 'EP'` and `USA_AGENCY == 'hurdat_atl'`. Thus, zero physical observations are missing from IBTrACS globally.

### Missing Measurement Sentinel Mapping
Both datasets encode unmeasured meteorological parameters using distinct formats:
- **Minimum Central Pressure**:
  - In HURDAT2, missing central pressure is denoted by sentinel value `-999`. There are **861 missing pressure records** (4.04% of all observations) in 1980–2025, primarily during early formative or decaying depression/remnant stages in the 1980s and 1990s.
  - In IBTrACS, missing pressure is converted to an empty string (`''`). Across all 21266 matching observation pairs, exactly **861 HURDAT2 `-999` records** correspond to exactly **861 IBTrACS empty values** (100% concordance).
- **Maximum Sustained Wind**:
  - In HURDAT2, missing wind intensity is denoted by sentinel value `-99`. There are **17 missing wind records** (0.08% of all observations).
  - In IBTrACS, missing wind is represented by an empty string (`''`). Across matching observation pairs, exactly **17 HURDAT2 `-99` records** correspond to exactly **17 IBTrACS empty values** (100% concordance).
- **Interpolated Record Behavior**:
  - When bounding 6-hourly synoptic fixes have missing pressure, IBTrACS sets interpolated `USA_PRES` to empty string (`''`, 806 records). However, IBTrACS always interpolates `LAT` and `LON` linearly, producing zero missing coordinate values.

## 6. Audit Deliverables and Reproducibility

1. **Machine-Readable Storm Matching Table**: Preserved at `docs/reconciliation/storm_id_matching_1980_2025.csv` (743 storm rows with complete cross-referenced metadata, match classifications, and observation breakdowns).
2. **Audit Verification Script**: Executable via `scripts/clean/reconcile_hurdat_ibtracs.py` using `.venv/bin/python`.
3. **Source Integrity**: Checksums for `hurdat2-1851-2025-092326.txt` (`752027...`) and `ibtracs_na.csv` (`575580...`) confirmed unchanged.
