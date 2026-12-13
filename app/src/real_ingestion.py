"""Bank-native statement adapters with provenance and cent-exact reconciliation.

AI-assisted implementation. Source records remain private; no manual review is claimed.
"""
from pathlib import Path
from decimal import Decimal
from datetime import datetime
import re
import hashlib
import pandas as pd
import pdfplumber

MONEY = r'-?\s*\$?\s*[\d,]+\.\d{2}'
SECTIONS = {'Deposits and other additions':'deposits', 'ATM and debit card subtractions':'debit',
            'Other subtractions':'other', 'Service fees':'fees', 'Checks':'checks'}


def cents(value):
    clean = re.sub(r'\s', '', str(value))
    if not re.fullmatch(r'-?\$?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?', clean):
        raise ValueError('Invalid money value')
    return int(Decimal(clean.replace('$','').replace(',','')) * 100)


def iso(value, fmt):
    return datetime.strptime(value, fmt).date().isoformat()


def source_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_boa(path, accounts):
    rows, expected, coverage, issues = [], {}, [], []
    digest = source_hash(path)
    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or '' for page in pdf.pages]
    period = re.search(r'for ([A-Za-z]+ \d+, \d{4}) to ([A-Za-z]+ \d+, \d{4})', pages[0])
    if not period:
        raise ValueError('Bank of America statement period missing')
    start, end = [iso(x, '%B %d, %Y') for x in period.groups()]
    account = None
    section = None
    for page_number, text in enumerate(pages, 1):
        marker = re.search(r'Account number:\s*([\d ]{12,})', text)
        if marker:
            raw = re.sub(r'\s', '', marker.group(1))
            if raw not in accounts:
                accounts[raw] = f'BOA_{len(accounts)+1:02d}'
            new = accounts[raw]
            if new != account:
                section = None
            account = new
        if not account:
            continue
        if 'Beginning balance on ' in text:
            coverage.append(dict(account=account, start=start, end=end, source_file=Path(path).name, proof='PDF statement period'))
        for line_number, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if line.startswith('Beginning balance on ') or line.startswith('Ending balance on '):
                match = re.search(r'('+MONEY+r')$',line)
                if match:
                    expected[(account,'beginning' if line.startswith('Beginning') else 'ending')] = cents(match.group(1))
            for label, key in SECTIONS.items():
                match = re.fullmatch(re.escape(label)+r'\s+('+MONEY+r')', line)
                if match:
                    expected[(account,key)] = cents(match.group(1))
                if line in [label, label+' - continued']:
                    section = key
            match = re.match(r'^(\d{2}/\d{2}/\d{2})\s+(.+?)\s+(-?[\d,]+\.\d{2})$', line)
            if match:
                if section is None:
                    issues.append(dict(source_file=Path(path).name,page=page_number,line=line_number,issue='dated row without recognized section'))
                    continue
                day, description, value = match.groups()
                signed = cents(value)
                rows.append(dict(date=iso(day,'%m/%d/%y'), description=description, signed_cents=signed,
                    account=account, bank='Bank of America', section=section, source_file=Path(path).name,
                    source_page=page_number, source_line=line_number, source_id=f'{digest[:16]}:{page_number}:{line_number}',
                    coverage_start=start,coverage_end=end, date_basis='posted'))
            elif re.match(r'^\d{2}/\d{2}/\d{2}\b',line):
                issues.append(dict(source_file=Path(path).name,page=page_number,line=line_number,issue='unparsed dated row'))
    audits=[]
    for account in sorted({a for a,_ in expected}):
        for key in ['deposits','debit','other','checks','fees']:
            actual=sum(r['signed_cents'] for r in rows if r['account']==account and r['section']==key)
            amount=expected.get((account,key))
            audits.append(dict(source_file=Path(path).name,account=account,section=key,
                expected_cents=amount,extracted_cents=actual,difference_cents=None if amount is None else actual-amount,
                matched=amount is not None and actual==amount, row_count=sum(r['account']==account and r['section']==key for r in rows)))
        beginning=expected.get((account,'beginning'));ending=expected.get((account,'ending'))
        movement=sum(r['signed_cents'] for r in rows if r['account']==account)
        audits.append(dict(source_file=Path(path).name,account=account,section='balance equation',
            expected_cents=ending,extracted_cents=None if beginning is None else beginning+movement,
            difference_cents=None if beginning is None or ending is None else beginning+movement-ending,
            matched=beginning is not None and ending is not None and beginning+movement==ending,
            row_count=sum(r['account']==account for r in rows)))
    return rows, audits, coverage, issues


def read_capital(path):
    rows, issues, audits = [], [], []
    digest=source_hash(path)
    with pdfplumber.open(path) as pdf:
        pages=[page.extract_text() or '' for page in pdf.pages]
    period=re.search(r'([A-Z][a-z]{2} \d+, \d{4}) - ([A-Z][a-z]{2} \d+, \d{4})\s*\|',pages[0])
    if not period:raise ValueError('Capital One statement period missing')
    start,end=[iso(x,'%b %d, %Y') for x in period.groups()]
    section=None; holder='CAPITAL_ONE'; holder_alias={}; totals={}; summary={}
    pattern=re.compile(r'^([A-Z][a-z]{2} \d{1,2})\s+([A-Z][a-z]{2} \d{1,2})\s+(.+?)\s+(-\s*)?\$([\d,]+\.\d{2})$')
    def date_for(value):
        options=[datetime.strptime(f'{value} {year}','%b %d %Y').date() for year in {int(start[:4]),int(end[:4])}]
        valid=[x for x in options if start<=x.isoformat()<=end]
        if len(valid)!=1:raise ValueError('Unresolved posted date')
        return valid[0].isoformat()
    # Summary includes payments and other credits separately; audit the two together below.
    for line in pages[0].splitlines():
        for label in ['Payments','Other Credits','Transactions','Cash Advances','Fees Charged','Interest Charged']:
            m=re.search(r'\b'+re.escape(label)+r'\s*([+\-])\s*\$([\d,]+\.\d{2})',line)
            if m:summary[label]=cents(m.group(2))*(-1 if m.group(1)=='-' else 1)
    for pn,text in enumerate(pages,1):
        if pn==2:continue # reverse legal terms, never transaction data
        for ln,line in enumerate(text.splitlines(),1):
            line=line.strip()
            h=re.search(r'#(\d+): (Payments, Credits and Adjustments|Transactions)(?: \(Continued\))?$',line)
            if h:
                token=h.group(1)
                if token not in holder_alias:holder_alias[token]=f'CAPITAL_CARD_{len(holder_alias)+1:02d}'
                holder=holder_alias[token]
                section='credits' if h.group(2).startswith('Payments') else 'transactions'
            if line=='Fees':section='fees'
            if line=='Interest Charged':section='interest'
            for label,key in [('Total Transactions for This Period','transactions'),('Total Fees for This Period','fees'),('Total Interest for This Period','interest')]:
                m=re.match(re.escape(label)+r'\s+\$([\d,]+\.\d{2})',line)
                if m:totals[key]=cents(m.group(1))
            m=pattern.match(line)
            if m and section:
                transaction,posted,description,negative,value=m.groups()
                signed=cents(value)*(-1 if negative else 1)
                rows.append(dict(date=date_for(posted), transaction_date=datetime.strptime(transaction+' '+start[:4],'%b %d %Y').date().isoformat(),
                    description=description,signed_cents=signed,account='CAPITAL_ONE',card_alias=holder,bank='Capital One',section=section,
                    source_file=Path(path).name,source_page=pn,source_line=ln,source_id=f'{digest[:16]}:{pn}:{ln}',
                    coverage_start=start,coverage_end=end,date_basis='posted'))
            elif section=='interest':
                m=re.match(r'^Interest Charge on (Purchases|Cash Advances|Other Balances)\s+\$([\d,]+\.\d{2})$',line)
                if m and cents(m.group(2)):
                    rows.append(dict(date=end,description='Statement interest on '+m.group(1),signed_cents=cents(m.group(2)),
                        account='CAPITAL_ONE',bank='Capital One',section='interest',source_file=Path(path).name,
                        source_page=pn,source_line=ln,source_id=f'{digest[:16]}:{pn}:{ln}',coverage_start=start,coverage_end=end,date_basis='statement closing date'))
            if not m and re.match(r'^[A-Z][a-z]{2} \d{1,2}\s+[A-Z][a-z]{2} \d{1,2}\b',line):
                issues.append(dict(source_file=Path(path).name,page=pn,line=ln,issue='unparsed dated row'))
    for key in ['transactions','fees','interest','credits']:
        actual=sum(r['signed_cents'] for r in rows if r['section']==key)
        amount=(summary.get('Payments',0)+summary.get('Other Credits',0)) if key=='credits' else totals.get(key)
        audits.append(dict(source_file=Path(path).name,account='CAPITAL_ONE',section=key,expected_cents=amount,extracted_cents=actual,
            difference_cents=None if amount is None else actual-amount,matched=amount is not None and actual==amount,row_count=sum(r['section']==key for r in rows)))
    prior=re.search(r'Previous Balance\s+(-?\$[\d,]+\.\d{2})',pages[0])
    ending=re.search(r'New Balance\s*=\s*(-?\$[\d,]+\.\d{2})',pages[0])
    if prior and ending:
        actual=cents(prior.group(1))+sum(r['signed_cents'] for r in rows)
        expected=cents(ending.group(1))
        audits.append(dict(source_file=Path(path).name,account='CAPITAL_ONE',section='balance equation',expected_cents=expected,
            extracted_cents=actual,difference_cents=actual-expected,matched=actual==expected,row_count=len(rows)))
    else:
        issues.append(dict(source_file=Path(path).name,page=1,line=0,issue='Capital One balance summary missing'))
    return rows,audits,[dict(account='CAPITAL_ONE',start=start,end=end,source_file=Path(path).name,proof='PDF statement period')],issues


def read_amex(path):
    frame=pd.read_csv(path,dtype=str)
    if set(frame.columns)!= {'Date','Description','Amount'}:raise ValueError('Unsupported American Express columns')
    rows=[];digest=source_hash(path)
    for index,row in frame.iterrows():
        rows.append(dict(date=iso(row.Date,'%m/%d/%Y'),description=row.Description,signed_cents=cents(row.Amount),
            account='AMEX_01',bank='American Express',section='csv',source_file=Path(path).name,
            source_page=None,source_line=index+2,source_id=f'{digest[:16]}:csv:{index+2}',date_basis='CSV date',
            coverage_start=None,coverage_end=None))
    return rows


def collect(data_root):
    root=Path(data_root);rows=[];audits=[];coverage=[];issues=[];accounts={}
    for file in sorted((root/'pdfs/bank_of_america').glob('*.pdf')):
        r,a,c,i=read_boa(file,accounts);rows+=r;audits+=a;coverage+=c;issues+=i
    for file in sorted((root/'pdfs/capital_one').glob('*.pdf')):
        r,a,c,i=read_capital(file);rows+=r;audits+=a;coverage+=c;issues+=i
    for file in sorted((root/'american_express').glob('*.csv')):rows+=read_amex(file)
    attestation=root/'coverage_attestation.json'
    if attestation.exists():
        import json
        verified=json.loads(attestation.read_text())
        amex=[r for r in rows if r['bank']=='American Express']
        if verified.get('american_express_complete') is True and verified.get('account_count')==1 and amex:
            coverage.append(dict(account='AMEX_01',start=min(r['date'] for r in amex),end=max(r['date'] for r in amex),source_file='24 CSV exports; user attestation',proof='User-confirmed complete exports; observed boundary dates; not PDF-reconciled'))
    return pd.DataFrame(rows),pd.DataFrame(audits),pd.DataFrame(coverage).drop_duplicates(),pd.DataFrame(issues)
