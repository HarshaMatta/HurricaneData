import csv
from datetime import datetime
from pathlib import Path

# Resolve MISO daily directory across repo structures
candidates = [
    Path('Energy_Data/raw/commodity_prices/energy'),
    Path('../Energy_Data/raw/commodity_prices/energy'),
    Path('../../Energy_Data/raw/commodity_prices/energy'),
    Path('data/raw/commodity_prices/energy'),
]
miso_dir = next((c for c in candidates if c.is_dir()), None)
if not miso_dir:
    raise FileNotFoundError("MISO directory not found in candidate paths.")

# Resolve output destination
out_candidates = [
    Path('Weather_Commodity_Data/docs/miso_daily_validation.csv'),
    Path('docs/miso_daily_validation.csv'),
]
dest_file = next((c for c in out_candidates if c.parent.is_dir()), Path('miso_daily_validation.csv'))

with open(dest_file, 'w', newline='') as dest:
    writer = csv.writer(dest)
    writer.writerow(['file', 'operating_date_EST', 'node', 'LMP_rows', 'numeric_hours', 'missing_price', 'duplicate_LMP_rows'])
    for path in sorted(miso_dir.glob('MISO_*_final_*.csv')):
        with path.open('r', encoding='utf-8', errors='ignore') as f:
            first = f.readline()
            day = datetime.strptime(f.readline().strip(), '%m/%d/%Y').date()
            assert day.strftime('%Y%m%d') == path.name.split('_')[1]
            for line in f:
                if line.startswith('Node,Type,Value,'):
                    break
            rows = [r for r in csv.reader(f) if r[:3] == ['LOUISIANA.HUB', 'Hub', 'LMP']]
        valid = missing = 0
        for row in rows:
            assert len(row) == 27
            for v in row[3:]:
                try:
                    float(v.replace(',', ''))
                    valid += 1
                except ValueError:
                    missing += 1
        writer.writerow([str(path), day, 'LOUISIANA.HUB', len(rows), valid, missing, max(0, len(rows) - 1)])
