"""Run from the collection root with Python 3.11+. Raw responses are immutable."""
import csv
import hashlib
import io
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

sources = []
def add(sector, name, url):
    sources.append((sector, name, url))

for series in 'DCOILWTICO DCOILBRENTEU DHHNGSP DGASUSGULF DDFUELUSGULF DHOILNYH DJFUELUSGULF DPROPANEMBTX WPU0811 WPU0911 WPU066 WPU0652'.split():
    sector = 'forestry' if series in ('WPU0811','WPU0911') else 'other' if series.startswith('WPU') else 'energy'
    add(sector,series+'.csv','https://fred.stlouisfed.org/graph/fredgraph.csv?id='+series)
for code in 'RWTC RBRTE EER_EPMRU_PF4_RGC_DPG EER_EPD2DXL0_PF4_RGC_DPG EER_EPD2F_PF4_Y35NY_DPG EER_EPJK_PF4_RGC_DPG EER_EPLLPA_PF4_Y44MB_DPG'.split():
    add('energy',code+'.xls','https://www.eia.gov/dnav/pet/hist_xls/'+code+'d.xls')
add('energy','RNGWHHD.xls','https://www.eia.gov/dnav/ng/hist_xls/RNGWHHDd.xls')
add('energy','US_LNG_exports.xls','https://www.eia.gov/dnav/ng/hist_xls/N9133US3m.xls')
worldbank='https://thedocs.worldbank.org/en/doc/74e8be41ceb20fa0da750cda2f6b9e4e-0050012026/related/CMO-Historical-Data-Monthly.xlsx'
add('other','Pink_Sheet_official.xlsx',worldbank)
add('other','Pink_Sheet_Oct2026.xlsx','https://raw.githubusercontent.com/dubilava/markets/main/data/raw/CMO-Historical-Data-Monthly_2026-10-02.xlsx')
for name, asset in [('livestock-prices','5536'),('wholesale-prices','5538')]:
    add('livestock',name+'.xlsx','https://www.ers.usda.gov/media/'+asset+'/'+name+'.xlsx')
for id in ['deqi-uken','svms-9yya','uuhv-5etw','7spn-fbua','8uye-ieij','ehic-wtxb','7is6-abe5','ehs5-yac3','g92w-8cn7','v85y-3hep','an4w-mnp7','cvu8-kpyk','dtp5-fwp8']:
    sector = 'agriculture' if id in ('g92w-8cn7','v85y-3hep','an4w-mnp7') else 'other'
    add(sector,id+'.csv','https://agtransport.usda.gov/api/views/'+id+'/rows.csv?accessType=DOWNLOAD')
    add(sector,id+'.json','https://agtransport.usda.gov/api/views/'+id+'.json')

add('energy', 'ERCOT_2025.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=1177737535')
add('energy', 'ERCOT_2024.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=1065471230')
add('energy', 'ERCOT_2023.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=969805139')
add('energy', 'ERCOT_2022.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=886632075')
add('energy', 'ERCOT_2021.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=814922832')
add('energy', 'ERCOT_2020.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=751356439')
add('energy', 'ERCOT_2019.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=694284436')
add('energy', 'ERCOT_2018.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=642564849')
add('energy', 'ERCOT_2017.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=592992943')
add('energy', 'ERCOT_2016.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=547016749')
add('energy', 'ERCOT_2015.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=505283161')
add('energy', 'ERCOT_2014.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=468452453')
add('energy', 'ERCOT_2013.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=387418681')
add('energy', 'ERCOT_2012.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=318479612')
add('energy', 'ERCOT_2011.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=318479607')
add('energy', 'ERCOT_2010.zip', 'https://www.ercot.com/misdownload/servlets/mirDownload?doclookupId=318479603')
add('agriculture', 'feed_grains.csv', 'https://www.ers.usda.gov/media/5766/feed-grains-yearbook-tables-all-years.csv')
add('soft_commodities', 'citrus.csv', 'https://www.ers.usda.gov/media/6502/citrus-production-bearing-acreage-yield-equivalent-on-tree-returns-juice.csv')

add('agriculture', 'oilseeds.csv', 'https://www.ers.usda.gov/media/5218/all-tables-oil-crops-yearbook.csv')
add('agriculture', 'rice.csv', 'https://www.ers.usda.gov/media/5664/us-rough-and-milled-rice-prices-monthly-and-marketing-year.csv')
add('agriculture', 'sugar.csv', 'https://www.ers.usda.gov/media/5170/world-us-and-mexican-sugar-and-corn-sweetener-prices.csv')
add('livestock', 'historical_meat.csv', 'https://www.ers.usda.gov/media/5028/historical-monthly-price-spread-data-for-beef-pork-broilers.csv')
add('other', 'Omaha_ethanol.pdf', 'https://dwee.nebraska.gov/sites/default/files/publications/66_Ethanol_1.pdf')

add('forestry','public_prices.csv.gz','https://mihiarc.github.io/stumpage-us/data/public_prices.csv.gz')

add('energy', 'ICEelectric_2014.xls', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2014final.xls')
add('energy', 'ICEelectric_2015.xls', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2015final.xls')
add('energy', 'ICEelectric_2016.xls', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2016final.xls')
add('energy', 'ICEelectric_2017.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2017final.xlsx')
add('energy', 'ICEelectric_2018.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2018final.xlsx')
add('energy', 'ICEelectric_2019.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2019final.xlsx')
add('energy', 'ICEelectric_2020.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2020final.xlsx')
add('energy', 'ICEelectric_2021.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2021final.xlsx')
add('energy', 'ICEelectric_2022.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2022final.xlsx')
add('energy', 'ICEelectric_2023.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2023final.xlsx')
add('energy', 'ICEelectric_2024.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2024final.xlsx')
add('energy', 'ICEelectric_2025.xlsx', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-2025final.xlsx')
add('energy', 'ICEelectric_earlier.zip', 'https://www.eia.gov/electricity/wholesale/xls/archive/ice_electric-historical.zip')

add('agriculture', 'tree_nuts.csv', 'https://www.ers.usda.gov/media/6512/tree-nuts-bearing-acreage-yield-gross-returns-per-acre-production-grower-price-and-supply-and-availability.csv')

def download(item):
    sector, name, url = item
    record = dict(sector=sector,name=name,url=url,utc=datetime.now(timezone.utc).isoformat())
    try:
        with urlopen(url,timeout=35) as response:
            raw=response.read()
        suffix=Path(name).suffix
        if suffix=='.csv':
            header=next(csv.reader(io.StringIO(raw.decode('latin1'))))
            if len(header)<2 or ('fredgraph' in url and name[:-4] not in header): raise ValueError('unexpected CSV header')
        elif suffix=='.gz' and not raw.startswith(bytes.fromhex('1f8b')): raise ValueError('unexpected gzip')
        elif suffix=='.pdf' and not raw.startswith(b'%PDF'): raise ValueError('unexpected PDF')
        elif suffix=='.json': json.loads(raw)
        elif suffix in ('.xlsx','.zip') and not raw.startswith(b'PK'): raise ValueError('unexpected workbook')
        elif suffix=='.xls' and not raw.startswith(bytes.fromhex('d0cf11e0')): raise ValueError('unexpected workbook')
        digest=hashlib.sha256(raw).hexdigest()
        path=Path('data/raw/commodity_prices')/sector/(Path(name).stem+'_'+digest[:12]+suffix)
        path.parent.mkdir(parents=True,exist_ok=True)
        try:
            with path.open('xb') as out: out.write(raw)
        except FileExistsError:
            if hashlib.sha256(path.read_bytes()).hexdigest()!=digest: raise ValueError('existing file mismatch')
        record.update(status='saved',path=str(path),sha256=digest,bytes=len(raw))
    except Exception as exc: record.update(status='failed',error=str(exc))
    return record

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=10) as pool: records=list(pool.map(download,sources))
    folder=Path('docs');folder.mkdir(exist_ok=True)
    log=folder/('retrieval_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    with log.open('x') as out:json.dump(records,out,indent=2)
