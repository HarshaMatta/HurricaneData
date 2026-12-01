from pathlib import Path
import csv, io, zipfile
import pandas as pd

energy_candidates = [
    Path('Weather_Commodity_Data/data/raw/commodity_prices/energy'),
    Path('data/raw/commodity_prices/energy')
]
energy_dir = next((c for c in energy_candidates if c.is_dir()), None)
if not energy_dir:
    raise FileNotFoundError("Energy directory not found in candidate paths.")

out_candidates = [
    Path('Weather_Commodity_Data/docs/wholesale_power_validation.csv'),
    Path('docs/wholesale_power_validation.csv')
]
dest_file = next((c for c in out_candidates if c.parent.is_dir()), Path('wholesale_power_validation.csv'))

records = []
earlier_dir = energy_dir / 'ICEelectric_earlier'

# 1. Read extracted earlier files if present, else read zip
if earlier_dir.is_dir():
    for f in sorted(earlier_dir.glob('*.xls')):
        try:
            table = pd.read_excel(f)
        except Exception:
            continue
        for hub, group in table.groupby(table.columns[0]):
            dates = pd.to_datetime(group.iloc[:, 1], errors='coerce')
            valid = pd.to_numeric(group.iloc[:, 6], errors='coerce').notna() & dates.notna()
            if not valid.any():
                continue
            keys = group.iloc[:, 1:4]
            a = dates[valid].min()
            b = dates[valid].max()
            records.append([str(earlier_dir), f.name, hub, a.date(), b.date(), len(group), int(valid.sum()), int((~valid).sum()), int(keys.duplicated().sum()), len(set(pd.bdate_range(a, b)) - set(dates))])
else:
    for path in sorted(energy_dir.glob('ICEelectric_earlier*.zip')):
        with zipfile.ZipFile(path) as z:
            books = [(member, io.BytesIO(z.read(member))) for member in z.namelist() if member.endswith('.xls')]
        for member, book in books:
            try:
                table = pd.read_excel(book)
            except Exception:
                continue
            for hub, group in table.groupby(table.columns[0]):
                dates = pd.to_datetime(group.iloc[:, 1], errors='coerce')
                valid = pd.to_numeric(group.iloc[:, 6], errors='coerce').notna() & dates.notna()
                if not valid.any():
                    continue
                keys = group.iloc[:, 1:4]
                a = dates[valid].min()
                b = dates[valid].max()
                records.append([str(path), member, hub, a.date(), b.date(), len(group), int(valid.sum()), int((~valid).sum()), int(keys.duplicated().sum()), len(set(pd.bdate_range(a, b)) - set(dates))])

# 2. Read annual workbooks
for path in sorted(energy_dir.glob('ICEelectric_[0-9]*.*')):
    if path.suffix in ('.xls', '.xlsx'):
        try:
            table = pd.read_excel(path)
        except Exception:
            continue
        for hub, group in table.groupby(table.columns[0]):
            dates = pd.to_datetime(group.iloc[:, 1], errors='coerce')
            valid = pd.to_numeric(group.iloc[:, 6], errors='coerce').notna() & dates.notna()
            if not valid.any():
                continue
            keys = group.iloc[:, 1:4]
            a = dates[valid].min()
            b = dates[valid].max()
            records.append([str(path), '', hub, a.date(), b.date(), len(group), int(valid.sum()), int((~valid).sum()), int(keys.duplicated().sum()), len(set(pd.bdate_range(a, b)) - set(dates))])

if records:
    with open(dest_file, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow('file member hub first_trade last_trade rows usable_weighted_average missing_date_or_price duplicate_trade_delivery_window weekday_dates_without_trades_including_holidays'.split())
        w.writerows(records)
