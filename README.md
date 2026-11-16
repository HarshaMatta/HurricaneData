# Hurricane Climatology

A modular, reproducible pipeline for acquiring, cleaning, standardizing, and synthesizing historical tropical cyclone datasets into unified climatology records.

---

## Project Structure

```text
hurricane-climatology/
│
├── data/
│   ├── raw/                    # Original downloads
│   │   ├── hurdat2/
│   │   ├── ibtracs/
│   │   ├── extended_best_track/
│   │   ├── atcf/
│   │   ├── era5/
│   │   ├── oisst/
│   │   ├── rainfall/
│   │   ├── storm_surge/
│   │   └── damage/
│   │
│   ├── processed/              # Cleaned, standardized data
│   │   ├── storms/
│   │   ├── observations/
│   │   └── environmental/
│   │
│   └── final/                  # Unified climatology datasets
│
├── scripts/
│   ├── download/               # Data acquisition
│   ├── clean/                  # Parsing and normalization
│   └── merge/                  # Dataset integration
│
├── docs/
│   └── data_sources.md         # Sources, versions, coverage
│
└── README.md
```

---

## Directory Overview

### `data/`
- **`data/raw/`**: Unmodified raw files downloaded from source providers (e.g., NOAA NHC, NCEI, ECMWF, CIRA). Files here are treated as immutable.
- **`data/processed/`**: Harmonized and cleaned intermediate datasets:
  - `storms/`: Standardized storm metadata, naming, and lifecycle classification.
  - `observations/`: Quality-controlled track points, wind radii, pressure measurements, and surface observations.
  - `environmental/`: Collocated environmental features (SST, shear, moisture fields).
- **`data/final/`**: Unified climatological datasets ready for analysis, modeling, and visualization.

### `scripts/`
- **`download/`**: Scripts and utilities for automated data acquisition via APIs, FTP, or HTTP downloads.
- **`clean/`**: Parsers, validators, and normalization routines converting heterogeneous raw formats into standardized schemas.
- **`merge/`**: Integration logic combining track observations, environmental covariates, and impact/damage metrics into master climatology datasets.

### `docs/`
- Documentation including data provenance, versions, spatial/temporal coverage, and schema specifications (see [docs/data_sources.md](docs/data_sources.md)).

---

## Workflow

1. **Acquisition**: Run scripts in `scripts/download/` to populate `data/raw/`.
2. **Standardization**: Run scripts in `scripts/clean/` to produce harmonized outputs in `data/processed/`.
3. **Integration**: Execute scripts in `scripts/merge/` to generate final analytical tables in `data/final/`.
