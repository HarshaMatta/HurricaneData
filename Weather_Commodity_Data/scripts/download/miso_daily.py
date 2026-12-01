"""Fill the missing 2025 Q1 quarterly report with unchanged public daily CSVs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta,datetime,timezone
from pathlib import Path
from urllib.request import urlopen
import hashlib,json
def acquire(day):
    stamp=day.strftime('%Y%m%d');name='MISO_'+stamp+'_final.csv'
    url='https://docs.misoenergy.org/marketreports/'+stamp+'_rt_lmp_final.csv'
    rec=dict(name=name,url=url,sector='energy',utc=datetime.now(timezone.utc).isoformat())
    try:
        with urlopen(url,timeout=25) as f:raw=f.read()
        if b'LOUISIANA.HUB' not in raw or b'HE24' not in raw[:1500].replace(b' ',b''):raise ValueError('unexpected daily schema')
        digest=hashlib.sha256(raw).hexdigest()
        p=Path('data/raw/commodity_prices/energy')/(name[:-4]+'_'+digest[:12]+'.csv')
        try:
            with p.open('xb') as f:f.write(raw)
        except FileExistsError:
            if hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('existing file mismatch')
        rec.update(status='saved',path=str(p),sha256=digest,bytes=len(raw))
    except Exception as exc:rec.update(status='failed',error=str(exc))
    return rec
if __name__=='__main__':
    dates=[date(2025,1,1)+timedelta(days=i) for i in range(90)]
    with ThreadPoolExecutor(5) as pool:rows=list(pool.map(acquire,dates))
    log=Path('docs')/('retrieval_miso_daily_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    with log.open('x') as out:json.dump(rows,out,indent=2)
