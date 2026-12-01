"""Validate selected historical price columns. Requires openpyxl, xlrd and pdftotext."""
import calendar, csv, glob, json, re, subprocess
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
import openpyxl, xlrd

groups=defaultdict(list)
def put(p,name,unit,freq,kind,dt,v):
    try: float(str(v).strip().replace(',','')); ok=True
    except (TypeError,ValueError):ok=False
    groups[(str(p),name,unit,freq,kind)].append((dt,ok))
def month(x):return list(calendar.month_abbr).index(str(x)[:3].title())
def join(r,keys):return ' | '.join(str(r[k]).strip() for k in keys)
base_dir = Path('Weather_Commodity_Data/data/raw/commodity_prices') if Path('Weather_Commodity_Data/data/raw/commodity_prices').is_dir() else Path('data/raw/commodity_prices')
for p in sorted(base_dir.glob('*/*')):
    n=p.name
    if n.startswith(('ICEelectric','MISO_')) or p.is_dir():continue  # Separate multi-vintage wholesale-power audit.
    if p.suffix in ('.json','.zip'):continue
    if p.suffix=='.gz' or n.startswith('public_prices'):
        if p.suffix=='.gz' and (p.parent / 'public_prices.csv').exists():continue
        if p.suffix=='.gz':
            import gzip
            f_in = gzip.open(p,'rt',encoding='utf-8')
        else:
            f_in = p.open('r',encoding='utf-8')
        with f_in as f:
            for r in csv.DictReader(f):
                if r['is_estimated']!='false':continue
                q=r['quarter']
                put(p,join(r,['source_name','region_name','species_name','product_name','grade','market_type']),r['original_unit'],'Q' if q else 'Y',r['price_basis'],date(int(r['year']),3*int(q)-2 if q else 1,1),r['original_price'])
        continue
    if p.suffix=='.xls':
        w=xlrd.open_workbook(p);s=w.sheet_by_index(1);label=s.cell_value(2,1)
        for i in range(3,s.nrows):
            dt=xlrd.xldate_as_datetime(s.cell_value(i,0),w.datemode).date()
            put(p,label,label.split('(')[-1].strip(')'), 'M' if n.startswith('US_LNG') else 'D','export unit price' if n.startswith('US_LNG') else 'physical spot',dt,s.cell_value(i,1))
        continue
    if p.suffix=='.xlsx':
        wb=openpyxl.load_workbook(p,data_only=True,read_only=True)
        if n.startswith('Pink'):
            rows=list(wb['Monthly Prices'].values)
            for row in rows[6:]:
                if not re.fullmatch(r'\d{4}M\d{2}',str(row[0])):continue
                dt=date(int(row[0][:4]),int(row[0][-2:]),1)
                for j,title in enumerate(rows[4][1:],1):
                    if title:put(p,title.strip(),rows[5][j],'M','World Bank benchmark; specification in Description',dt,row[j])
        else:
            rows=list(wb['Historical'].values);head='';sub=''
            for j,unit in enumerate(rows[3][1:],1):
                if not unit:continue
                if rows[0][j]:head=rows[0][j];sub=''
                if rows[1][j]:sub=rows[1][j]
                label=' | '.join(str(x).strip() for x in (head,sub,rows[2][j]) if x)
                for row in rows[4:]:
                    if isinstance(row[0],datetime):put(p,label,unit,'M','USDA physical market quote',row[0].date(),row[j])
        continue
    if p.suffix=='.pdf':
        s=subprocess.check_output(['pdftotext','-layout',str(p),'-']).decode()
        for line in s.splitlines():
            m=re.match(r'^\s*(\d{4})\s+(?:¹\s+)?(\$.*)',line)
            if m:
                vals=re.findall(r'\$([\d.]+)|\b(NA)\b',m[2]);assert len(vals)==13
                for j,(v,na) in enumerate(vals[:12],1):put(p,'Omaha fuel ethanol rack','USD/gal','M','rack; includes RIN from 2021',date(int(m[1]),j,1),v)
        continue
    with p.open(encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if 'observation_date' in r:
                id=n.split('_')[0];unit='index 1982=100' if id.startswith('WPU') else 'USD/bbl' if 'OIL' in id and id!='DHOILNYH' else 'USD/MMBtu' if id=='DHHNGSP' else 'USD/gal'
                put(p,id,unit,'M' if id.startswith('WPU') else 'D','BLS producer price index' if id.startswith('WPU') else 'EIA physical spot',date.fromisoformat(r['observation_date']),r[id])
            elif n.startswith('feed_grains'):
                if r['frequency']=='Monthly' and 'price' in r['attribute'].lower():
                    put(p,join(r,['table_name','commodity','geography','attribute']),r['unit'],'M',r['attribute'],date(int(r['year']),month(r['timeperiod']),1),r['amount'])
            elif n.startswith(('citrus','tree_nuts')):
                if 'Price' in r['variable']:
                    start=month(r['year_start_month']); annual=r['month']=='NA'
                    m=start if annual else month(r['month'])
                    put(p,join(r,['table_name','commodity_element','market_segment','geographic_extent']),r['unit'],'Y' if annual else 'M',('grower price' if n.startswith('tree_nuts') else 'grower equivalent on-tree return'),date(int(r['year_value'][:4])+int(m<start),m,1),r['value'])
            elif n.startswith('oilseeds'):
                if r['Timeperiod_Desc'] not in calendar.month_name[1:] or not re.search(r'price|received by',r['Attribute_Desc'],re.I):continue
                m=month(r['Timeperiod_Desc']);year=int(r['Marketing_Year'][:4])+int(m<month(r['MY_Definition']))
                put(p,join(r,['Table_number','Commodity_Desc2','Attribute_Desc2','Geography_Desc2']),r['Unit_Desc'],'M',r['Attribute_Desc'],date(year,m,1),r['Amount'])
            elif n.startswith('rice'):
                if r['REFERENCE_PERIOD_DESCRIPTION'].title() not in calendar.month_name[1:]:continue
                put(p,join(r,['TABLE_NUMBER','COMMODITY_DESCRIPTION','CLASS_DESCRIPTION','LOCATION_DESCRIPTION']),r['UNIT_DESCRIPTION'],'M',r['STATISTIC_DESCRIPTION']+'; August-start marketing year',date(int(r['YEAR'])+int(month(r['REFERENCE_PERIOD_DESCRIPTION'])<8),month(r['REFERENCE_PERIOD_DESCRIPTION']),1),r['VALUE'])
            elif n.startswith('sugar'):
                if r['Period_cat']=='Month' and r['Year_cat']=='Calendar' and r['Period_desc'][:3] in list(calendar.month_abbr)[1:]:
                    put(p,join(r,['Table_name','Commodity_desc','Commodity_desc2','Geographic_extent2','Attribute_desc']),r['Unit'],'M',r['Attribute_desc'],date(int(r['Year']),month(r['Period_desc']),1),r['Value'])
            elif n.startswith('historical_meat'):
                put(p,r['Data_Item'],r['Units'],'M','ERS price/spread as labelled',date(int(r['Year']),int(r['Month-number']),1),r['Value'])
            else:
                id=n.split('_')[0];ds=r.get('Date',r.get('DATE',''));dt=None
                for fmt in ('%m/%d/%Y','%Y %b %d','%Y %B %d','%B %Y','%b %Y','%Y-%m-%d','%m/%d/%Y %I:%M:%S %p'):
                    try:dt=datetime.strptime(ds,fmt).date();break
                    except ValueError:pass
                if dt is None:raise ValueError((p,ds))
                dims=[k for k in ['Commodity','Market Name','Market Type','Source','Location','River System Location','Origin Name','Destination Name','Company','Train_Type','Year-Month Bid For','Origin','Destination','Container Size'] if k in r and not (k=='Location' and 'Market Name' in r)]
                cfg={'g92w-8cn7':(['Bid'],'USD/bu','cash bid or 30-day-arrival bid'),'v85y-3hep':(['Basis','Bid','Futures Price'],'USD/bu','provider-labelled basis, physical bid or nearby future as named'),'an4w-mnp7':(['Price Spread'],'USD/bu','destination minus origin bid'),'dtp5-fwp8':(['Rate'],'USD/container','physical freight quote'),'cvu8-kpyk':(['Bid'],'USD/car','secondary railcar bid'),'ehs5-yac3':(['Gulf_To_Japan','PNW_To_Japan','Gulf_PNW_Spread'],'USD/metric ton','route freight assessment or published differential'),'8uye-ieij':(['Truck','Rail','Barge','Gulf_Vessel','Pacific_Vessel'],'index 2017=100','transport cost index'),'deqi-uken':(['Rate'],'percent of tariff','spot barge quote'),'svms-9yya':(['One Month Ahead Rate'],'percent of tariff','forward freight quote'),'uuhv-5etw':(['Three Month Ahead Rate'],'percent of tariff','forward freight quote'),'7spn-fbua':(['Price Per Ton'],'USD/ton','calculated physical freight rate')}
                cols,unit,kind=cfg[id]
                for col in cols:put(p,join(r,dims+[ ])+' | '+col,unit,'M' if id in ('ehs5-yac3','dtp5-fwp8') else 'W',kind,dt,r[col])

out=[]
for (p,label,unit,freq,kind),rows in groups.items():
    dates=[dt for dt,ok in rows];valid=[dt for dt,ok in rows if ok];v=sorted(set(dt for dt in valid if 1980<=dt.year<=2025))
    if not v:continue
    a,b=v[0],v[-1]
    inside={dt for dt in dates if a<=dt<=b}
    if freq=='M':expected=(b.year-a.year)*12+b.month-a.month+1
    elif freq=='Q':expected=(b.year-a.year)*4+(b.month-a.month)//3+1
    elif freq=='Y':expected=b.year-a.year+1
    elif freq=='W':expected=(b-a).days//7+1
    else:expected=sum((a+timedelta(i)).weekday()<5 for i in range((b-a).days+1))
    out.append([p,label,unit,freq,kind,min(dates),max(dates),len(rows),len(valid),len(rows)-len(valid),len(dates)-len(set(dates)),a,b,len(v),expected-len(inside),','.join(str(y) for y in sorted(set(range(1980,2026))-{dt.year for dt in v}))])
out_candidates = [Path('Weather_Commodity_Data/docs/series_validation.csv'), Path('docs/series_validation.csv')]
dest_file = next((c for c in out_candidates if c.parent.is_dir()), Path('series_validation.csv'))
with open(dest_file,'w',newline='') as f:
    w=csv.writer(f);w.writerow('file series unit frequency measurement raw_first_stamp raw_last_stamp raw_rows numeric_rows missing_or_suppressed duplicate_stamps target_first_numeric target_last_numeric target_unique_numeric target_calendar_slots_minus_reported_inside_numeric_span missing_target_years'.split());w.writerows(out)
