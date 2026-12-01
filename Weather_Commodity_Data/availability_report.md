# North Atlantic storms and commodity prices

Of 129 candidate instruments, 90 have an acquired price, quote, settlement, index or spread matching their recorded definition. The other 39 have a source lead. The collection contains 175 immutable data files and 13 provider metadata files. The research window is 1980–2025. Full original downloads can extend beyond it.

| Sector | Acquired | Source only | Examples of the acquired measurements |
|---|---:|---:|---|
| energy | 15 | 10 | WTI and Gulf fuels, LNG export prices, Texas and Louisiana power |
| agriculture | 35 | 8 | Gulf arrival bids, grain basis, milled rice, feed, sugar, pecans |
| soft commodities | 7 | 3 | Florida processed fruit grower prices, international coffee and cocoa benchmarks |
| forestry | 5 | 3 | Softwood lumber and wood pulp PPIs, Georgia and Texas stumpage |
| livestock | 9 | 3 | Slaughter steers, feeders, lean hogs, boxed beef, poultry and eggs |
| other | 19 | 12 | Barge quotes, ocean freight, ethanol rack, fertilizer, resins and metals |

## Coverage examples

| Measurement | Native frequency | First numeric in target | Last numeric in target |
|---|---|---|---|
| Cushing WTI | daily | 1986-01-02 | 2025-12-31 |
| Gulf Coast conventional regular gasoline | daily | 1986-06-02 | 2025-12-31 |
| Henry Hub pipeline gas | daily | 1997-01-07 | 2025-12-31 |
| Gulf Coast ultra-low-sulfur diesel | daily | 2006-06-14 | 2025-12-31 |
| ERCOT Houston Hub real-time settlement point price | 15-min | 2010-12-01 | 2025-12-31 |
| MISO Louisiana Hub real-time LMP | hourly | 2022-10-01 | 2025-12-31 |
| Corn — Louisiana Gulf 30-day arrival bid | weekly | 2000-01-07 | 2025-12-26 |
| Corn — Louisiana Gulf basis | weekly | 2007-01-05 | 2025-12-26 |
| Louisiana long-grain milled rice | monthly | 1980-01-01 | 2025-12-01 |
| Florida oranges for processing — grower equivalent on-tree return | annual | 1980-10-01 | 2025-10-01 |
| Cotton, A Index — World Bank benchmark | monthly | 1980-01-01 | 2025-12-01 |
| Omaha fuel ethanol rack | monthly | 1982-01-01 | 2025-12-01 |
| Southern Plains negotiated slaughter steers | monthly | 2000-01-01 | 2025-11-01 |
| Georgia dock broiler price | monthly | 2000-01-01 | 2016-04-01 |
| Southeast Texas pine sawtimber stumpage | annual | 2005-01-01 | 2025-01-01 |
| St. Louis downbound spot barge tariff quote | weekly | 2004-01-07 | 2025-12-30 |
| Gulf–Japan grain ocean freight | monthly | 1996-01-01 | 2025-12-01 |

## Validation and access gaps

The Texas archive contains 11,527,950 settlement-point observations. No duplicate point/type/local-interval/DST keys or missing prices were found. Houston Hub has one fewer quarter-hour interval than expected on November 3, 2013. The original file and gap are preserved. Four container-route/size series contain repeated monthly timestamps; each has three extra rows. Check them before use.

Monthly averages and annual crop prices can support a different question from a daily landfall response. Florida grower prices and international cotton benchmarks have long histories. Single-expiry ICE FCOJ and Cotton No. 2 settlements remain outstanding. Other gaps include individual CME contracts, listed options, city temperature derivatives, securities-market closes and proprietary Gulf petrochemical and ammonia assessments. Coverage, cost and entitlement for those series are unresolved. The historical CME hurricane contract was delisted in 2014.

The World Bank workbook came from a checksum-matched archived copy after the official endpoint returned 403. The USDA ocean charts resolved to their underlying data table. The recent MISO quarters are supplemented by 90 daily files. Earlier Louisiana coverage remains unresolved. Nasdaq Data Link, exchange archives, NASS/AMS and institutional databases are documented as alternate routes where relevant. The source search is not an exhaustive census of every vendor or market.

## Files

Open commodity_inventory.csv for the economic hypotheses and source mappings. data_availability.csv is the complete candidate-by-candidate coverage table. docs/source_documentation.md describes definitions, licensing and retrieval. The manifest and validation CSVs provide checksums, usable observation counts, gaps and duplicate checks. Unzip both archives into the same directory to place the raw files under data/raw/commodity_prices/. All empirical analysis remains outside this collection.
