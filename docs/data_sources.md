# Data Sources, Versions, and Coverage

This document tracks all primary datasets used in the Hurricane Climatology project, including their source repositories, versions, temporal/spatial coverage, and retrieval notes.

---

## 1. Tropical Cyclone Track & Best Track Datasets

### HURDAT2 (NOAA NHC)
- **Description**: National Hurricane Center's North Atlantic and Northeast/North Central Pacific best track database.
- **Provider**: NOAA / National Hurricane Center (NHC)
- **Temporal Coverage**: 
  - Atlantic Basin (AL): 1851 – present (1851–2025 in current official release)
  - East/Central Pacific Basin (EP/CP): 1949 – present
- **Spatial Coverage**: North Atlantic Basin (AL), Northeast & North Central Pacific
- **Temporal Resolution**: 6-hourly (00, 06, 12, 18 UTC) with supplemental landfall / peak intensity points
- **Variables**: Storm ID, Name, Date/Time, Record Identifier, Status of System, Latitude, Longitude, Maximum Sustained Wind (kt), Minimum Central Pressure (mb), 34/50/64 kt Wind Radii by quadrant (NE, SE, SW, NW).
- **Format**: Comma-delimited hierarchical text (`.txt`)
- **Source URL**: [https://www.nhc.noaa.gov/data/#hurdat](https://www.nhc.noaa.gov/data/#hurdat)
- **Preserved Raw Files**:
  - `data/raw/hurdat2/hurdat2-1851-2025-092326.txt` (7,071,568 bytes, SHA-256: `75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4`)
  - `data/raw/hurdat2/hurdat2-format-atl-1851-2021.pdf` (227,296 bytes, SHA-256: `918d1b332c4b4a5a27544141cead95d375cede55b19f72503a35f3123541475e`)
- **Audit Metrics (Atlantic 1851–2025)**:
  - 1,988 unique storms across 175 seasons
  - 55,524 total observations (1851-06-25 to 2025-11-01)
  - Overlap window (1980–2025): 738 storms, 21,335 observations
- **Standardized Processed Datasets**:
  - `data/processed/north_atlantic/hurdat2/storms.parquet` (49,571 bytes, SHA-256: `36ba9cd1815fa800b3016a25785eca0a395bcc661aa2c4b8cf4b17ab46d57304`): Storm-level metadata across 1,988 cyclones (1851–2025).
  - `data/processed/north_atlantic/hurdat2/observations.parquet` (740,010 bytes, SHA-256: `c2548afbb6e89a6b9bf49aa6561531b09bbf76cdf9ae402c4c636a05ef0a2ca8`): 55,524 empirical best-track observation fixes. Zero synthetic interpolations.
- **Validation Suite**:
  - [docs/hurdat2_validation_report.md](hurdat2_validation_report.md) (All 7/7 invariants passed).

### IBTrACS (NOAA NCEI)
- **Description**: International Best Track Archive for Climate Stewardship. Merges best track data from all Regional Specialized Meteorological Centers (RSMCs) and Tropical Cyclone Warning Centers (TCWCs).
- **Provider**: NOAA / National Centers for Environmental Information (NCEI)
- **Version**: v04r01
- **Temporal Coverage**: 1848 – present (global); target analysis window: 1980–2025
- **Spatial Coverage**: Global (all ocean basins: WP, SI, EP, NA, SP, NI, SA)
- **Temporal Resolution**: 3-hourly / 6-hourly interpolated
- **Format**: NetCDF, CSV
- **Source URL**: [https://www.ncei.noaa.gov/products/international-best-track-archive](https://www.ncei.noaa.gov/products/international-best-track-archive)
- **Official CSV Directory**: [https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/](https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/)
- **Local Preserved Datasets**:
  - `data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv` (145,369,034 bytes, 312,394 total rows, 306,541 rows across 4,922 unique storms in 1980–2025 window)
  - `data/raw/ibtracs/ibtracs.WP.list.v04r01.csv` (114,737,486 bytes, 249,319 rows for Western Pacific archive)
  - `data/raw/ibtracs/IBTrACS_SerialNumber_NameMapping_v04r01_20261112.txt` (977,296 bytes)
- **Standardized Processed Datasets**:
  - `data/processed/ibtracs/ibtracs_na.csv` (14,119,325 bytes, SHA-256: `57558085b325f9c5bd60475ed88c2bbbe69a732bf5984998805749e957368700`): Full North Atlantic subset (41,685 rows x 174 columns, 1980–2026).
  - `data/processed/ibtracs/ibtracs_na.parquet` (876,715 bytes, SHA-256: `dee3df914b37639507de6b57fbad3a7ae312b85efc6e30343c02b5c57d83be72`): North Atlantic Parquet dataset with exact missing value preservation.
  - `data/processed/storms/ibtracs_storms.parquet` (4,922 rows x 17 cols, ~170 KB): Global storm metadata (1980–2025).
  - `data/processed/observations/ibtracs_observations.parquet` (306,541 rows x 174 cols, ~7.6 MB): Global observation-level records (1980–2025).
- **Schema & Metadata Artifacts**:
  - Extracted Units Dictionary: [docs/ibtracs_column_units.json](ibtracs_column_units.json) (174 column definitions)
  - Full Missingness & Basin Audit: [docs/ibtracs_audit_summary.md](ibtracs_audit_summary.md)
  - Invariant Validation Suite Report: [docs/ibtracs_validation_report.md](ibtracs_validation_report.md) (All 6/6 tests passed)
  - North Atlantic Acquisition & Audit Report: [docs/north_atlantic_audit_report.md](north_atlantic_audit_report.md)
- **Ingestion & Parsing Notes**:
  - `skiprows=[1]` is required when loading with pandas to drop the unit definitions in row 1.
  - Set `keep_default_na=False` with custom whitespace null tokens (`['', ' ', ...]`) so the North Atlantic basin code (`'NA'`) is preserved as a string rather than cast to `NaN`.
  - Multi-basin reconciliation: 4,543 single-basin storms + (379 cross-basin storms * 2) = 5,301 total basin memberships across 4,922 unique storms.

### Extended Best Track (EBT)
- **Description**: Extended Best Track dataset providing structural and vortex parameters not historically in HURDAT2 (e.g., radius of maximum wind, eye diameter, outer closed isobar pressure and radius).
- **Provider**: Colorado State University (CSU) / CIRA / NOAA NESDIS (Demaria et al.)
- **Temporal Coverage**: 1988 – present (Atlantic and East Pacific)
- **Variables**: Radius of maximum winds (RMW), radius of outermost closed isobar (ROCI), outer pressure (Poci), eye diameter, wind radii.
- **Format**: Text / ASCII
- **Source URL**: [https://rammb.cira.colostate.edu/research/tropical_cyclones/tc_extended_best_track_dataset/](https://rammb.cira.colostate.edu/research/tropical_cyclones/tc_extended_best_track_dataset/)

### ATCF (Automated Tropical Cyclone Forecasting System)
- **Description**: Operational deck files from the Automated Tropical Cyclone Forecasting System.
- **Provider**: Joint Typhoon Warning Center (JTWC) / National Hurricane Center (NHC)
- **Decks**:
  - `a-deck`: Model forecasts and objective aids
  - `b-deck`: Best track (in-progress operational)
  - `f-deck`: Fixes (satellite, radar, aircraft reconnaissance)
- **Format**: ATCF comma-separated flat files
- **Source URL**: [https://ftp.nhc.noaa.gov/atcf/](https://ftp.nhc.noaa.gov/atcf/)

---

## 2. Environmental & Atmospheric Reanalysis

### ERA5 Reanalysis
- **Description**: Fifth-generation ECMWF atmospheric reanalysis of the global climate.
- **Provider**: European Centre for Medium-Range Weather Forecasts (ECMWF) / Copernicus Climate Change Service (C3S)
- **Temporal Coverage**: 1940 – present
- **Spatial Resolution**: 0.25° x 0.25° (atmosphere), 37 vertical pressure levels
- **Temporal Resolution**: Hourly
- **Key Variables**: Sea level pressure (MSLP), 850 hPa & 200 hPa winds (vertical wind shear), mid-tropospheric relative humidity (700-500 hPa), vorticity, potential intensity proxies.
- **Format**: GRIB / NetCDF via Copernicus CDS API

### OISST (NOAA Optimum Interpolation Sea Surface Temperature)
- **Description**: NOAA 1/4° Daily Optimum Interpolation Sea Surface Temperature (DOISST), blending satellite and in-situ observations.
- **Provider**: NOAA / NCEI
- **Version**: v2.1
- **Temporal Coverage**: 1981 – present
- **Spatial Resolution**: 0.25° global grid
- **Temporal Resolution**: Daily
- **Key Variables**: Sea Surface Temperature (SST), SST Anomaly
- **Format**: NetCDF

---

## 3. Impact & Surface Datasets

### Precipitation / Rainfall
- **Datasets**: NOAA Stage IV / NCEP CPC Global Unified Precipitation / NASA IMERG
- **Coverage**: Continental US (Stage IV) / Global (IMERG, CPC)
- **Variables**: Accumulated rainfall, precipitation rates associated with TC landfalls.
- **Format**: NetCDF, GRIB2, GeoTIFF

### Storm Surge
- **Datasets**: NOAA CO-OPS Tide Gauge High Water Marks, NOAA SLOSH model hindcasts, SURGEDAT database.
- **Coverage**: US Atlantic and Gulf Coasts, Caribbean
- **Variables**: Peak water level, storm surge height, inundation levels.
- **Format**: CSV, GeoJSON, Shapefile

### Damage & Socio-Economic Impacts
- **Datasets**: NOAA NCEI Storm Events Database, Billion-Dollar Weather and Climate Disasters.
- **Coverage**: 1950 – present (US and territories)
- **Variables**: Direct/indirect deaths, injuries, property damage (USD normalized/adjusted for inflation), crop damage.
- **Format**: CSV, JSON
- **Source URL**: [https://www.ncdc.noaa.gov/stormevents/](https://www.ncdc.noaa.gov/stormevents/)
