# North Atlantic Hurricane Data Acquisition & Audit Report

- **Report Date**: 2026-11-16 05:16:44 UTC
- **Scope**: North Atlantic Tropical Cyclone Observations from NOAA HURDAT2 and IBTrACS
- **Status**: Verified and Independently Accessible

## 1. Executive Summary & Dataset Comparison

| Metric                            | NOAA HURDAT2                                                     | IBTrACS North Atlantic                                           |
|-----------------------------------|------------------------------------------------------------------|------------------------------------------------------------------|
| Dataset Name                      | Atlantic Hurricane Database (HURDAT2)                            | IBTrACS v04r01 (BASIN == 'NA')                                   |
| Official Source Agency            | NOAA National Hurricane Center (NHC)                             | NOAA NCEI (synthesized from NHC & JTWC)                          |
| Basin Identifier                  | AL (Atlantic)                                                    | NA (North Atlantic)                                              |
| Primary File Path                 | data/raw/hurdat2/hurdat2-1851-2025-092326.txt                    | data/processed/ibtracs/ibtracs_na.csv                            |
| File Size                         | 7,071,568 bytes (6.74 MB)                                        | 14,119,325 bytes (13.46 MB)                                      |
| SHA-256 Checksum                  | 75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4 | 57558085b325f9c5bd60475ed88c2bbbe69a732bf5984998805749e957368700 |
| Temporal Coverage (Full)          | 1851-06-25 00:00 UTC to 2025-11-01 06:00 UTC (1851–2025)         | 1980-07-17 00:00 UTC to 2026-10-22 18:00 UTC (1980–2026)         |
| Total Seasons Covered             | 175 seasons (1851–2025)                                          | 47 seasons (1980–2026)                                           |
| Total Observations (Full)         | 55,524 observations                                              | 41,685 observations                                              |
| Total Unique Storms (Full)        | 1,988 unique storms                                              | 753 unique storms                                                |
| Overlap Window (1980–2025) Storms | 738 storms                                                       | 743 storms                                                       |
| Overlap Window (1980–2025) Obs    | 21,335 observations                                              | 41,227 observations                                              |
| Temporal Resolution               | 6-hourly synoptic (00, 06, 12, 18 UTC) + landfall/peak fixes     | 3-hourly interpolated (00, 03, 06, 09, 12, 15, 18, 21 UTC)       |
| Columns / Features                | 21 fixed columns (wind, pressure, 34/50/64kt radii)              | 174 columns (WMO, US, international RSMC, kinematics)            |

## 2. File Provenance and Checksums

### NOAA HURDAT2 (Raw Historical Archive)
- **Source URL**: `https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt`
- **Format Specification**: `https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atl-1851-2021.pdf`
- **Preserved Local Path**: `data/raw/hurdat2/hurdat2-1851-2025-092326.txt`
- **File Size**: 7,071,568 bytes
- **SHA-256**: `75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4`
- **Documentation Path**: `data/raw/hurdat2/hurdat2-format-atl-1851-2021.pdf` (227,296 bytes)

### IBTrACS North Atlantic Subset (Processed Extracted Archive)
- **Parent Source**: `data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv` (NOAA NCEI v04r01)
- **Preserved Local CSV**: `data/processed/ibtracs/ibtracs_na.csv`
- **CSV Size**: 14,119,325 bytes (13.47 MB)
- **CSV SHA-256**: `57558085b325f9c5bd60475ed88c2bbbe69a732bf5984998805749e957368700`
- **Preserved Local Parquet**: `data/processed/ibtracs/ibtracs_na.parquet`
- **Parquet Size**: 876,715 bytes (0.84 MB)
- **Parquet SHA-256**: `dee3df914b37639507de6b57fbad3a7ae312b85efc6e30343c02b5c57d83be72`

## 3. Storm Classification Breakdown

### HURDAT2 Observations by Status (1851–2025)

| Status Code   |   Observations | Description                                                   | % Total   |
|---------------|----------------|---------------------------------------------------------------|-----------|
| TS            |          20572 | Tropical Storm (tropical cyclone, 34-63 kt)                   | 37.1%     |
| HU            |          15779 | Hurricane (tropical cyclone of hurricane intensity, >= 64 kt) | 28.4%     |
| TD            |           9388 | Tropical Depression (tropical cyclone, < 34 kt)               | 16.9%     |
| EX            |           6444 | Extratropical Cyclone (cold-core system of any intensity)     | 11.6%     |
| LO            |           1775 | Low (remnant low / non-convective low)                        | 3.2%      |
| SS            |            758 | Subtropical Storm (subtropical cyclone, >= 34 kt)             | 1.4%      |
| SD            |            355 | Subtropical Depression (subtropical cyclone, < 34 kt)         | 0.6%      |
| DB            |            315 | Disturbance (tropical disturbance)                            | 0.6%      |
| WV            |            138 | Tropical Wave (incipient tropical wave)                       | 0.2%      |

### IBTrACS North Atlantic Observations by USA_STATUS (1980–2026)

| Status Code   |   Observations | Description                                                   | % Total   |
|---------------|----------------|---------------------------------------------------------------|-----------|
| TS            |          14201 | Tropical Storm (tropical cyclone, 34-63 kt)                   | 34.1%     |
| HU            |           9251 | Hurricane (tropical cyclone of hurricane intensity, >= 64 kt) | 22.2%     |
| TD            |           8215 | Tropical Depression (tropical cyclone, < 34 kt)               | 19.7%     |
| EX            |           4669 | Extratropical Cyclone (cold-core system of any intensity)     | 11.2%     |
| LO            |           3224 | Low (remnant low / non-convective low)                        | 7.7%      |
| SS            |            870 | Subtropical Storm (subtropical cyclone, >= 34 kt)             | 2.1%      |
| DB            |            641 | Disturbance (tropical disturbance)                            | 1.5%      |
| SD            |            338 | Subtropical Depression (subtropical cyclone, < 34 kt)         | 0.8%      |
| WV            |            276 | Tropical Wave (incipient tropical wave)                       | 0.7%      |

## 4. Key Differences in Historical Coverage and Structure

1. **Historical Depth**: HURDAT2 provides 175 years of continuous Atlantic best-track records (1851–2025), containing **1,250 pre-1980 storms** and **34,189 pre-1980 observations** not present in the IBTrACS since-1980 file.
2. **Temporal Sampling Frequency**: In the common 1980–2025 period, IBTrACS contains nearly double the observations of HURDAT2 (**41,227 vs. 21,335**, a ratio of ~1.93x). This occurs because HURDAT2 reports strictly at synoptic 6-hourly intervals (00, 06, 12, 18 UTC) with supplemental landfall/peak fixes, whereas IBTrACS provides 3-hourly interpolated track points.
3. **Basin Taxonomy (`AL` vs `NA`)**: HURDAT2 strictly uses the NHC basin identifier `AL` (Atlantic). IBTrACS uses the global standard basin code `NA` (North Atlantic) and subbasin codes (`CS` for Caribbean Sea, `GM` for Gulf of Mexico).
4. **Storm Count Concordance**: In the 1980–2025 window, all 738 HURDAT2 storms are present in IBTrACS. IBTrACS contains 5 additional storm identifiers in `NA`: 1 Eastern Pacific cross-over storm that entered the Bay of Campeche (*Hurricane Barbara 2013, `EP022013`*) and 4 operational ATCF systems that were tracked operationally but retired from official HURDAT2 numbers.
5. **Format & Feature Breadth**: HURDAT2 is a comma-delimited hierarchical ASCII flat-file with 21 core parameters. IBTrACS is a 174-column table providing multi-agency wind/pressure observations, storm kinematics, and radius parameters.
