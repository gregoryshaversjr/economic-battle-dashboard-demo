"""Read labeled monthly planned amounts without inventing transaction history."""
import calendar,re
from datetime import date
from decimal import Decimal
from .transactions import CATEGORIES


def parse_budget(text, month):
    coverage=re.search(r'Coverage:\s*(\d{4}-\d{2}-\d{2})\s+to\s+(\d{4}-\d{2}-\d{2})',text,re.I)
    if coverage:
        from .service import analyze
        import pandas as pd
        records=[]
        for line in text.splitlines():
            if not re.match(r'^\s*\d{4}-\d{2}-\d{2}',line):continue
            parts=[part.strip() for part in line.split('|')]
            if len(parts)!=5:raise ValueError('History rows need Date | Description | Amount | Type | Category.')
            day,label,amount,kind,category=parts
            records.append(dict(date=day,description=label,amount=amount.replace('$','').replace(',',''),kind=kind,category=category,account='Uploaded history'))
        if not records:raise ValueError('No dated history rows found. Use Date | Description | Amount | Type | Category.')
        result=analyze({'mode':'csv','csv':pd.DataFrame(records).to_csv(index=False),'start':coverage[1],'end':coverage[2],'reviewed':True,'synthetic':False})
        result['meta'].update(source='pdf_upload',label='Uploaded dated budget history',temporary_upload=True)
        return result
    if not re.fullmatch(r'\d{4}-\d{2}',str(month or '')):
        raise ValueError('For a budget PDF, choose the month this budget applies to.')
    try:
        start=date.fromisoformat(month+'-01');days=calendar.monthrange(start.year,start.month)[1]
    except ValueError:raise ValueError('Choose a valid budget month.') from None
    if not re.search(r'\bbudget\b',text,re.I):
        raise ValueError('Unsupported PDF. A personal budget needs a Budget heading and labeled monthly amounts.')
    if re.search(r'\b(?:weekly|annual|yearly|biweekly)\b',text,re.I):
        raise ValueError('Use monthly amounts only; weekly or annual budgets need conversion before upload.')
    rows=[];totals={};seen=set()
    for line in text.splitlines():
        match=re.fullmatch(r'\s*([A-Za-z][A-Za-z &/()\-]{1,70}?)\s*(?::|\||\s+)\s*\$?([\d,]+\.\d{2}|[\d,]+)\s*',line)
        if not match:
            if re.search(r'\$\s*-?[\d,]+|\d+\.\d{2}\s*$',line):
                raise ValueError('An amount could not be read clearly. Use one labeled monthly amount per line, without planned/actual columns or negative amounts.')
            continue
        label,amount=match.groups();key=label.lower().strip();cents=int(Decimal(amount.replace(',',''))*100)
        if key in {'total spending','total expenses','total income','remaining income','remaining','balance','total'}:
            totals[key]=cents;continue
        if key in seen:raise ValueError('Repeated budget labels are ambiguous. Use one monthly amount for each label.')
        seen.add(key)
        kind='income' if re.search(r'income|salary|payroll|wages',key) else 'expense'
        category=next((c for c in CATEGORIES if c.lower()==key),None)
        category=category or next((c for word,c in [('rent','Housing'),('mortgage','Housing'),('groc','Groceries'),('food','Groceries'),('util','Utilities'),('electric','Utilities'),('transport','Transport'),('dining','Dining'),('fee','Fees')] if word in key),'Other')
        rows.append({'label':label.strip(),'amount':cents/100,'cents':cents,'kind':kind,'category':category})
    if not rows or not any(r['kind']=='expense' for r in rows):
        raise ValueError('No clear budget amounts found. Use lines such as Income: $4,000.00 and Rent: $1,200.00. Tables need Category and Amount columns; one amount per line. Scans need selectable text first.')
    expense=sum(r['cents'] for r in rows if r['kind']=='expense');income=sum(r['cents'] for r in rows if r['kind']=='income')
    for key,expected in [('total spending',expense),('total expenses',expense),('total income',income),('remaining income',income-expense),('remaining',income-expense)]:
        if key in totals and totals[key]!=expected:raise ValueError('Budget totals do not match the labeled amounts. Check for missing rows or annual/weekly figures before retrying.')
    return {'schema_version':1,'meta':{'source':'budget_pdf','label':'Uploaded monthly budget - planned amounts','synthetic':False,'budget_month':month,'coverage_start':str(start),'coverage_end':f'{month}-{days:02d}','covered_days':days,'transaction_count':0,'gross_expenses':expense/100,'income':income/100,'remaining':(income-expense)/100,'temporary_upload':True},'budget_rows':rows,'transactions':[],'metrics':[],'errors':[],'audit':[],'forecasts':[]}
