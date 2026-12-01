"""Acquire publicly posted quarterly real-time MISO archives. Preserve original ZIPs."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
from urllib.request import Request,urlopen
from commodity_prices import download
from datetime import datetime, timezone
def acquire(period):
    year,q=period
    attempts=[]
    for sep in ['_','-']:
        name=f'{year}{sep}{q}_RT_LMPs.zip'
        url='https://docs.misoenergy.org/marketreports/'+name
        try:
            with urlopen(Request(url,method='HEAD'),timeout=12) as response:pass
        except Exception as exc:
            attempts.append(dict(url=url,name=name,sector='energy',status='failed',error=str(exc),utc=datetime.now(timezone.utc).isoformat()))
            continue
        result=download(('energy','MISO_'+name,url))
        attempts.append(result)
        if result['status']=='saved':break
    return attempts
if __name__=='__main__':
    quarters=[(year,q) for year in range(2013,2026) for q in ['Jan-Mar','Apr-Jun','Jul-Sep','Oct-Dec']]
    with ThreadPoolExecutor(5) as pool:result=[r for batch in pool.map(acquire,quarters) for r in batch]
    with Path('docs/retrieval_miso_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json').open('x') as f:json.dump(result,f,indent=2)
