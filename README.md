# Hurricane Climatology

Explore historical tropical cyclone intensity and motion on a 1° × 1° grid, built from National Hurricane Center HURDAT2 tracks for the Atlantic and Northeast/North Central Pacific.

## Start with one cell

Open the [audit CSV](Storm_Data/final/climatology_audit_sample_v1.csv) and find **New Orleans offshore** (27.5°N, 90.5°W). From 1966 through 2025, eight storms had an eligible wind observation in this cell. Each storm counts once, using its strongest recorded wind inside the cell. One reached Category 3 or higher, so the historical exceedance fraction was **1/8 (12.5%)**.

## Open the map

From the repository root, with Python 3.11+ and `uv`:

```bash
uv sync --locked
uv run --locked python -m climatology.viewer
```

Open the address printed in the terminal. The map starts on the Gulf example. Under **Intensity**, the Category 3 row shows **12.5%** in the **At Least** column. With the viewer running on its default port, you can open the [full cell JSON](http://127.0.0.1:8080/api/cell?lat=27.5&lon=-90.5&basin=atlantic&window=since_1966). Use the printed port if it differs.

## Rebuild the data

If the archive, manifest, or audit CSV is missing from `Storm_Data/final/`, regenerate the outputs with:

```bash
uv run --locked python scripts/download/download_hurdat2.py --basin all --output-dir Storm_Data/raw/hurdat2
uv run --locked python scripts/build_climatology.py
```

## Look up a cell in Python

Run this from the repository root to get the Gulf cell’s full result as JSON. Change the coordinates to query another location. Use negative values for western longitudes.

```bash
uv run --locked python - <<'PY'
import json
from dataclasses import asdict

import climatology

result = climatology.lookup(
    lat=27.5, lon=-90.5, basin="atlantic", window="since_1966"
)
print(json.dumps(asdict(result), indent=2))
PY
```
