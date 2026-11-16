# IBTrACS Since-1980 Data Audit Report

- **Source File**: `data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv`
- **Total Rows**: 312,394
- **Total Columns**: 175
- **Full Date Range**: 1980-01-01 00:00:00 to 2026-11-12 00:00:00
- **Total Unique Storms**: 5,017

## Target Analysis Window (1980 through 2025-12-31 23:59:59)

- **In-Scope Observations**: 306,541
- **In-Scope Unique Storms**: 4,922
- **Post-Cutoff Records (2026+ active buffer)**: 5,853

## Basin Distribution (1980–2025)

| Basin Code   | Basin Name      |   Observations |   Storms |   Min Season |   Max Season | % Total   |
|--------------|-----------------|----------------|----------|--------------|--------------|-----------|
| WP           | Western Pacific |         102940 |     1507 |         1980 |         2025 | 33.6%     |
| SI           | South Indian    |          66248 |      903 |         1980 |         2026 | 21.6%     |
| EP           | Eastern Pacific |          48851 |     1136 |         1980 |         2025 | 15.9%     |
| NA           | North Atlantic  |          41227 |      743 |         1980 |         2025 | 13.4%     |
| SP           | South Pacific   |          31559 |      538 |         1980 |         2026 | 10.3%     |
| NI           | North Indian    |          15597 |      471 |         1980 |         2025 | 5.1%      |
| SA           | South Atlantic  |            119 |        3 |         2004 |         2011 | 0.0%      |

## Variable Missingness Audit by Category (1980–2025)

### Core Spatiotemporal & Metadata

| Variable   |   Present |   Missing | Missing %   |
|------------|-----------|-----------|-------------|
| SID        |   306,541 |         0 | 0.0%        |
| SEASON     |   306,541 |         0 | 0.0%        |
| NAME       |   306,541 |         0 | 0.0%        |
| ISO_TIME   |   306,541 |         0 | 0.0%        |
| BASIN      |   306,541 |         0 | 0.0%        |
| SUBBASIN   |   306,541 |         0 | 0.0%        |
| NATURE     |   306,541 |         0 | 0.0%        |
| LAT        |   306,541 |         0 | 0.0%        |
| LON        |   306,541 |         0 | 0.0%        |
| TRACK_TYPE |   306,541 |         0 | 0.0%        |
| DIST2LAND  |   306,541 |         0 | 0.0%        |
| LANDFALL   |   301,623 |     4,918 | 1.6%        |

### Official WMO Intensity

| Variable   |   Present |   Missing | Missing %   |
|------------|-----------|-----------|-------------|
| WMO_WIND   |   120,294 |   186,247 | 60.8%       |
| WMO_PRES   |   129,376 |   177,165 | 57.8%       |
| WMO_AGENCY |   138,340 |   168,201 | 54.9%       |

### US Agencies (NHC / JTWC)

| Variable    |   Present |   Missing | Missing %   |
|-------------|-----------|-----------|-------------|
| USA_AGENCY  |   130,835 |   175,706 | 57.3%       |
| USA_ATCF_ID |   260,451 |    46,090 | 15.0%       |
| USA_STATUS  |   174,677 |   131,864 | 43.0%       |
| USA_WIND    |   257,612 |    48,929 | 16.0%       |
| USA_PRES    |   157,109 |   149,432 | 48.7%       |
| USA_SSHS    |   306,541 |         0 | 0.0%        |

### US Wind Radii & Vortex Structure

| Variable   |   Present |   Missing | Missing %   |
|------------|-----------|-----------|-------------|
| USA_R34_NE |    73,671 |   232,870 | 76.0%       |
| USA_R50_NE |    38,186 |   268,355 | 87.5%       |
| USA_R64_NE |    23,656 |   282,885 | 92.3%       |
| USA_RMW    |   111,530 |   195,011 | 63.6%       |
| USA_EYE    |     4,113 |   302,428 | 98.7%       |
| USA_POCI   |   112,099 |   194,442 | 63.4%       |
| USA_ROCI   |   111,676 |   194,865 | 63.6%       |

### Regional RSMC / Warning Centers

| Variable      |   Present |   Missing | Missing %   |
|---------------|-----------|-----------|-------------|
| TOKYO_WIND    |    48,049 |   258,492 | 84.3%       |
| TOKYO_PRES    |    79,666 |   226,875 | 74.0%       |
| CMA_WIND      |    77,505 |   229,036 | 74.7%       |
| CMA_PRES      |    77,543 |   228,998 | 74.7%       |
| HKO_WIND      |    59,986 |   246,555 | 80.4%       |
| HKO_PRES      |    59,986 |   246,555 | 80.4%       |
| BOM_WIND      |    33,419 |   273,122 | 89.1%       |
| BOM_PRES      |    33,294 |   273,247 | 89.1%       |
| REUNION_WIND  |    33,541 |   273,000 | 89.1%       |
| REUNION_PRES  |    32,888 |   273,653 | 89.3%       |
| NEWDELHI_WIND |     9,467 |   297,074 | 96.9%       |
| NEWDELHI_PRES |     8,605 |   297,936 | 97.2%       |

### Kinematics & Motion

| Variable    |   Present |   Missing | Missing %   |
|-------------|-----------|-----------|-------------|
| STORM_SPEED |   306,534 |         7 | 0.0%        |
| STORM_DIR   |   306,534 |         7 | 0.0%        |

## Key Methodological Insights

1. **North Atlantic `NA` Basin Code**: Pandas default `read_csv` treats the string `'NA'` as NaN. Specifying `keep_default_na=False` with explicit whitespace tokens preserves all 41,227 North Atlantic track records.
2. **Whitespace Nulls**: Missing values across numeric fields (e.g., wind, pressure, radii) in IBTrACS CSVs are stored as single spaces (`' '`) rather than empty strings or standard null markers.
3. **Wind Radii Availability**: 34/50/64 kt quadrant wind radii (`USA_R34_NE`, etc.) are predominantly available from 2001 onwards when automated ATCF best track wind radii protocols were instituted.
4. **Multi-Agency Intensity Variations**: US Agency (`USA_WIND`) provides the most complete global wind coverage (84.1% present), while WMO (`WMO_WIND`) reflects official RSMC records (39.2% present), and regional agencies (Tokyo, CMA, BoM, Reunion) are populated only within their respective jurisdictions.
