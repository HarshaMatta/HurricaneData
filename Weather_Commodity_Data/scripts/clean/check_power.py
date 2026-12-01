import csv, glob, io, os, re, zipfile
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from xml.etree import ElementTree

def check(path):
    groups = defaultdict(set)
    counts = defaultdict(lambda: [0, 0])
    p = Path(path)
    
    def process_book(book):
        strings = [''.join(e.itertext()) for e in ElementTree.fromstring(book.read('xl/sharedStrings.xml'))]
        for sheet in book.namelist():
            if not re.fullmatch(r'xl/worksheets/sheet\d+.xml', sheet, re.I):
                continue
            xml = book.read(sheet)
            for match in re.finditer(rb'<row\b[^>]*>(.*?)</row>', xml, re.S):
                cells = re.findall(rb'<v>([^<]*)</v>', match[1])
                if len(cells) < 6:
                    continue
                day = strings[int(cells[0])]
                if '/' not in day:
                    continue
                area = strings[int(cells[4])] + " / " + strings[int(cells[5])]
                key = (day, cells[1], cells[2], strings[int(cells[3])])
                groups[area].add(key)
                counts[area][0] += 1
                try:
                    float(cells[6])
                except (IndexError, ValueError):
                    counts[area][1] += 1

    if p.suffix.lower() == '.xlsx':
        # Direct extracted Excel workbook
        with zipfile.ZipFile(path) as book:
            process_book(book)
    else:
        # Outer ZIP archive containing workbook
        with zipfile.ZipFile(path) as outer:
            for member in outer.namelist():
                with zipfile.ZipFile(io.BytesIO(outer.read(member))) as book:
                    process_book(book)

    out = []
    for area, keys in groups.items():
        days = {datetime.strptime(k[0], '%m/%d/%Y').date() for k in keys}
        a, b = min(days), max(days)
        n, missing = counts[area]
        daily = Counter(k[0] for k in keys)
        zone = ZoneInfo('America/Chicago')
        gaps = []
        for i in range((b - a).days + 1):
            day = a + timedelta(days=i)
            wall = datetime.combine(day, datetime.min.time(), zone)
            slots = int(((wall + timedelta(days=1)).astimezone(timezone.utc) - wall.astimezone(timezone.utc)).total_seconds() / 900)
            observed = daily[day.strftime('%m/%d/%Y')]
            if slots != observed:
                gaps.append(f'{day} ({slots-observed:+d})')
        out.append([path, area, a, b, n, missing, n - len(keys), (b - a).days + 1 - len(days), 96 * ((b - a).days + 1) - len(keys), '; '.join(gaps)])
    return out

if __name__ == '__main__':
    out_candidates = [
        Path('Weather_Commodity_Data/docs/power_validation.csv'),
        Path('docs/power_validation.csv'),
    ]
    dest_file = next((c for c in out_candidates if c.parent.is_dir()), Path('power_validation.csv'))

    # Check for extracted files first
    extracted_pattern = 'Weather_Commodity_Data/data/raw/commodity_prices/energy/ERCOT_*/rpt*.xlsx'
    extracted_pattern_rel = 'data/raw/commodity_prices/energy/ERCOT_*/rpt*.xlsx'
    files_to_check = sorted(glob.glob(extracted_pattern) or glob.glob(extracted_pattern_rel))
    
    if not files_to_check:
        # Fall back to zip files
        zip_pattern = 'Weather_Commodity_Data/data/raw/commodity_prices/energy/ERCOT*.zip'
        zip_pattern_rel = 'data/raw/*/energy/ERCOT*.zip'
        files_to_check = sorted(glob.glob(zip_pattern) or glob.glob(zip_pattern_rel))

    with open(dest_file, 'w', newline='') as file, ProcessPoolExecutor(3) as pool:
        writer = csv.writer(file)
        writer.writerow(['file', 'settlement_point', 'first_day', 'last_day', 'rows', 'missing_price', 'duplicate_local_interval_DST_key', 'absent_days_inside_span', '96_per_day_minus_unique_intervals_including_DST', 'local_dates_with_interval_count_difference_expected_minus_observed'])
        for results in pool.map(check, files_to_check):
            writer.writerows(results)
