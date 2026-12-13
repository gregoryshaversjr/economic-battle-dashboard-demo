"""Local-only, source-linked transaction review; public hosting never imports this route."""
import csv,json,re,tempfile,os
from pathlib import Path
from .transactions import CATEGORIES,TYPES
from .database import save_result
ROOT=Path(__file__).resolve().parents[2]
DATA=ROOT.parent/'my_data_and_models/data'
OUT=ROOT.parent/'my_data_and_models/results/real_analysis'
CUSTOM=ROOT/'data/local/custom_categories.json'

def atomic(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,indent=2));os.replace(temp,path)

def regular_companies(rows):
    """Conservative descriptive candidates, never inferred future due dates."""
    from collections import defaultdict
    from datetime import date
    from statistics import median
    groups=defaultdict(list)
    for row in rows:
        name=re.sub(r'^(?:MOBILE )?PURCHASE\s+\d{4}\s+','',row['description'].upper())
        name=name.split(' DES:')[0].split(' INDN:')[0]
        name=re.sub(r'\b\d{3}[-.]\d{3}[-.]?\d{4}\b','',name)
        name=re.sub(r'[#*]\d+','',name)
        name=re.sub(r'\s+',' ',name).strip()
        if name:groups[(name,row['account'],row['kind'])].append(row)
    found={}
    for (name,account,kind),group in groups.items():
        dates=sorted({date.fromisoformat(r['date']) for r in group})
        months={d.strftime('%Y-%m') for d in dates}
        if len(months)<3:continue
        days=[d.day for d in dates]
        # Circular day distance accommodates month-end posting shifts.
        tight_days=min(max((day-anchor)%31 for day in days) for anchor in days)<=8
        gaps=[(b-a).days for a,b in zip(dates,dates[1:])]
        regular_gaps=bool(gaps) and sum(11<=g<=17 or 26<=g<=35 for g in gaps)/len(gaps)>=.7
        amounts=[float(r['amount']) for r in group];mid=median(amounts)
        similar_amount=mid>0 and sum(abs(a-mid)<=.1*mid for a in amounts)/len(amounts)>=.8
        if not(tight_days or regular_gaps or similar_amount):continue
        item=found.setdefault(name,dict(name=name,source_ids=[],evidence=[]))
        item['source_ids'] += [r['source_id'] for r in group]
        reason=f'{len(group)} transactions across {len(months)} months'
        if tight_days or regular_gaps:reason+='; similar posting timing'
        if similar_amount:reason+='; similar amounts'
        item['evidence'].append(account+': '+reason)
    return sorted(found.values(),key=lambda item:item['name'])

def listing():
    if not (OUT/'analysis_summary.json').exists():raise ValueError('Run the local statement analysis first.')
    meta=json.loads((OUT/'analysis_summary.json').read_text())['primary']
    with (OUT/'transactions_for_review.csv').open() as f:rows=[r for r in csv.DictReader(f) if meta['coverage_start']<=r['date']<=meta['coverage_end']]
    rows.sort(key=lambda r:float(r['amount']),reverse=True)
    return dict(rows=rows,categories=CATEGORIES,types=sorted(TYPES),regular_companies=regular_companies(rows))

def save(payload,database):
    rows={r['source_id']:r for r in listing()['rows']}
    edits=payload.get('edits',[])
    if not isinstance(edits,list) or not 1<=len(edits)<=100:raise ValueError('Select 1–100 transactions.')
    category=payload.get('category','').strip()
    if not isinstance(category,str) or not re.fullmatch(r'[\w &/()\-]{1,40}',category):raise ValueError('Category must be 1–40 letters, numbers or spaces.')
    if category.casefold()=='other':category='Other'
    category=next((c for c in CATEGORIES if c.casefold()==category.casefold()),category)
    kind=payload.get('kind')
    if kind is not None and kind not in TYPES:raise ValueError('Invalid transaction type.')
    if len(set(edits))!=len(edits) or any(k not in rows for k in edits):raise ValueError('Unknown or repeated transaction selection.')
    if payload.get('confirmed') is not True:raise ValueError('Confirm your review before saving.')
    path=DATA/'category_confirmations.json';old=path.read_bytes() if path.exists() else None
    custom_old=CUSTOM.read_bytes() if CUSTOM.exists() else None;categories_old=list(CATEGORIES)
    items=json.loads(old) if old else []
    for key in edits:
        row=rows[key];items=[i for i in items if i['source_id']!=key]
        items.append(dict(source_id=key,date=row['date'],signed_cents=int(row['signed_cents']),category=category,kind=kind or row['kind'],detail='Reviewed and saved by user in local application',confirmed_by='user'))
    try:
        if category not in CATEGORIES:
            CATEGORIES.append(category)
            custom=json.loads(custom_old) if custom_old else [];atomic(CUSTOM,custom+[category])
        atomic(path,items)
        from run_real_analysis import run
        with tempfile.TemporaryDirectory() as directory:
            run(DATA,Path(directory),False)
            result=json.loads((Path(directory)/'dashboard_result_private.json').read_text())
            save_result(result,database)
            for source in Path(directory).iterdir():
                if source.is_file():os.replace(source,OUT/source.name)
        return dict(saved=len(edits),message='Saved. Forecasts recalculated.',**listing())
    except Exception:
        CATEGORIES[:]=categories_old
        if old is None:path.unlink(missing_ok=True)
        else:path.write_bytes(old)
        if custom_old is None:CUSTOM.unlink(missing_ok=True)
        else:CUSTOM.write_bytes(custom_old)
        raise
