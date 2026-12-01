"""Audit the requested Louisiana hub in each original quarterly market-wide report."""
from pathlib import Path
from datetime import datetime
import csv, zipfile
from collections import Counter

# Resolve MISO data directory across repo structures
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
    Path('Weather_Commodity_Data/docs/miso_validation.csv'),
    Path('docs/miso_validation.csv'),
]
dest_file = next((c for c in out_candidates if c.parent.is_dir()), Path('miso_validation.csv'))

extracted_dirs = sorted([d for d in miso_dir.iterdir() if d.is_dir() and d.name.startswith('MISO_')])
zip_files = sorted(miso_dir.glob('MISO_*.zip'))

with open(dest_file, 'w', newline='') as dest:
    w = csv.writer(dest)
    w.writerow('file member node first_day last_day days numeric_hourly_LMP missing_or_nonnumeric_hour duplicate_day_keys absent_days_in_span'.split())
    
    if extracted_dirs:
        # Read extracted files first
        for d in extracted_dirs:
            csv_files = [f for f in d.glob('*.csv')]
            if not csv_files:
                continue
            csv_path = csv_files[0]
            days = Counter()
            valid = missing = 0
            with csv_path.open('r', encoding='utf-8', errors='ignore') as src:
                for line in src:
                    if 'LOUISIANA.HUB' not in line:
                        continue
                    row = next(csv.reader([line.strip()]))
                    if row[1] != 'LOUISIANA.HUB' or row[3] != 'LMP':
                        continue
                    dt = datetime.strptime(row[0].split()[0], '%m/%d/%Y').date()
                    days[dt] += 1
                    assert len(row) == 28, (csv_path, row[:4])
                    for cell in row[4:]:
                        try:
                            float(cell.replace(',', ''))
                            valid += 1
                        except ValueError:
                            missing += 1
            if days:
                a, b = min(days), max(days)
                w.writerow([str(d), csv_path.name, 'LOUISIANA.HUB', a, b, len(days), valid, missing, sum(days.values()) - len(days), (b - a).days + 1 - len(days)])
    else:
        # Fallback to reading ZIP archives
        for p in zip_files:
            with zipfile.ZipFile(p) as archive:
                for n in archive.namelist():
                    if not n.lower().endswith('.csv'):
                        continue
                    days = Counter()
                    valid = missing = 0
                    with archive.open(n) as src:
                        for line in src:
                            if b'LOUISIANA.HUB' not in line:
                                continue
                            row = next(csv.reader([line.decode('utf-8', errors='ignore').strip()]))
                            if row[1] != 'LOUISIANA.HUB' or row[3] != 'LMP':
                                continue
                            dt = datetime.strptime(row[0].split()[0], '%m/%d/%Y').date()
                            days[dt] += 1
                            assert len(row) == 28, (p, row[:4])
                            for cell in row[4:]:
                                try:
                                    float(cell.replace(',', ''))
                                    valid += 1
                                except ValueError:
                                    missing += 1
                    if days:
                        a, b = min(days), max(days)
                        w.writerow([str(p), n, 'LOUISIANA.HUB', a, b, len(days), valid, missing, sum(days.values()) - len(days), (b - a).days + 1 - len(days)])
