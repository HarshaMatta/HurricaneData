# IBTrACS Standardization & Invariant Validation Report

- **Validation Date**: 2026-11-15 18:35:52 UTC
- **Raw Source**: `data/raw/ibtracs/ibtracs.since1980.list.v04r01.csv`
- **Observations Dataset**: `data/processed/observations/ibtracs_observations.parquet` (306,541 rows x 174 cols)
- **Storms Dataset**: `data/processed/storms/ibtracs_storms.parquet` (4,922 rows x 17 cols)
- **Overall Result**: **PASSED (6/6 Invariants)**

## 1. Test Invariants Summary

| Check                                 | Expected                                            | Observed                                                                                                                                                                                                                                                            | Status   |
|---------------------------------------|-----------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------|
| 1. Unique Storm Count                 | 4,922 unique storms                                 | Storms: 4,922, Obs SIDs: 4,922, Raw SIDs: 4,922                                                                                                                                                                                                                     | PASSED   |
| 2. Observation Count                  | 306,541 rows (1980–2025)                            | Parquet: 306,541, Raw in-scope: 306,541                                                                                                                                                                                                                             | PASSED   |
| 3. Primary Key Uniqueness             | 0 duplicate (sid, iso_time) pairs                   | 0 duplicates                                                                                                                                                                                                                                                        | PASSED   |
| 4. North Atlantic ('NA') Preservation | 41,227 obs, 743 storms in NA                        | Obs NA: 41,227, Storms NA: 743                                                                                                                                                                                                                                      | PASSED   |
| 5. Basin Sum Reconciliation           | 5,301 = 4,543 single + (379 multi * 2)              | Single: 4,543, Multi: 379, Sum: 5,301                                                                                                                                                                                                                               | PASSED   |
| 6. Missing Value Integrity            | Exact match in null counts (zero synthetic filling) | All checked fields matched exactly: wmo_wind: raw 186,247 vs parq 186,247, usa_wind: raw 48,929 vs parq 48,929, wmo_pres: raw 177,165 vs parq 177,165, usa_pres: raw 149,432 vs parq 149,432, tokyo_wind: raw 258,492 vs parq 258,492, storm_speed: raw 7 vs parq 7 | PASSED   |

## 2. Mathematical Reconciliation of Basin Discrepancy

A common question in IBTrACS climatology is why summing unique storms per basin yields **5,301**, while the global archive contains **4,922** unique storms.

- **Single-basin storms**: 4,543
- **Two-basin cross-over storms**: 379
- **Three+ basin storms**: 0
- **Reconciliation Formula**: $4,543 + (379 \times 2) = 5,301$

### Basin Breakdown Table

| basin   |   observations |   unique_storms | % observations   |
|---------|----------------|-----------------|------------------|
| EP      |          48851 |            1136 | 15.9%            |
| NA      |          41227 |             743 | 13.4%            |
| NI      |          15597 |             471 | 5.1%             |
| SA      |            119 |               3 | 0.0%             |
| SI      |          66248 |             903 | 21.6%            |
| SP      |          31559 |             538 | 10.3%            |
| WP      |         102940 |            1507 | 33.6%            |

### Sample Multi-Basin Cross-Over Storms

| sid           |   season | name         | genesis_basin   | basins_traversed   |   duration_hours |   max_wind_any |
|---------------|----------|--------------|-----------------|--------------------|------------------|----------------|
| 1980073S09133 |     1980 | DORIS:GLORIA | SI              | SI,SP              |              390 |            110 |
| 1980085S11135 |     1980 | UNNAMED      | SI              | SI,SP              |               48 |            nan |
| 1980088S14140 |     1980 | UNNAMED      | SP              | SP,SI              |               96 |             40 |
| 1980094N02179 |     1980 | CARMEN       | WP              | WP,EP              |              216 |             60 |
| 1980133N07149 |     1980 | ELLEN        | WP              | WP,EP              |              324 |            110 |
| 1980219N15165 |     1980 | MARGE        | WP              | WP,EP              |              258 |            110 |
| 1980269N15147 |     1980 | THELMA       | WP              | WP,EP              |              186 |             58 |
| 1980270N13165 |     1980 | VERNON       | WP              | WP,EP              |              228 |            105 |
| 1980323N04180 |     1980 | DINAH        | EP              | EP,WP              |              216 |            100 |
| 1981039S14153 |     1981 | EDDIE        | SP              | SP,SI              |              168 |             55 |

## 3. Data Integrity & Missingness Preservation

To ensure analytical fidelity, missing observations were never imputed or filled with arbitrary markers (such as `-999` or `0`). Every missing value in the raw CSV was preserved as a true IEEE `NaN` / PyArrow `null` in Parquet.

- `wmo_wind`: 186,247 nulls (60.8% missing)
- `usa_wind`: 48,929 nulls (16.0% missing)
- `tokyo_wind`: 258,492 nulls (84.3% missing, active only in WP)
- `storm_speed`: 7 nulls (7 observations missing)

