"""OCR and format-independent extraction proposals; users review before analysis."""
import csv
import io
import re
import subprocess
import tempfile
import os
from pathlib import Path
from datetime import datetime
import pdfplumber
from .service import analyze
from .transactions import CATEGORIES, TYPES


def read_document(path):
    texts=[];ocr=False
    with pdfplumber.open(path) as pdf:
        if len(pdf.pages)>60:raise ValueError('Choose no more than 60 pages.')
        for page in pdf.pages:
            text=page.extract_text() or ''
            if len(text.strip())<30:
                ocr=True
                with tempfile.TemporaryDirectory(prefix='ocr-page-') as folder:
                    image=Path(folder)/'page.png'
                    page.to_image(resolution=120).original.save(image)
                    try:
                        answer=subprocess.run(['tesseract',str(image),'stdout','-l','eng','--psm','6'],capture_output=True,timeout=40,check=True,env={**os.environ,"OMP_THREAD_LIMIT":"1"})
                    except FileNotFoundError:raise ValueError('OCR is unavailable on this server. Please retry after the service is updated.') from None
                    except (subprocess.TimeoutExpired,subprocess.CalledProcessError):raise ValueError('A scanned page could not be read. Try a clearer scan or fewer pages.') from None
                    text=answer.stdout.decode(errors='replace')
            texts.append(text)
    return '\n'.join(texts),ocr


def parse_date(value,year=None):
    value=value.replace('-','/')
    for fmt in ['%Y/%m/%d','%m/%d/%Y','%m/%d/%y']:
        try:return datetime.strptime(value,fmt).date().isoformat()
        except ValueError:pass
    if year:
        try:return datetime.strptime(value+'/'+str(year),'%m/%d/%Y').date().isoformat()
        except ValueError:pass
    return ''


def propose(text,ocr=False):
    rows=[];unparsed=[];years=re.findall(r'\b20\d{2}\b',text);year=int(years[0]) if years else None
    dates=re.findall(r'\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}/\d{1,2}/\d{2,4})\b',text)
    coverage=[]
    for line in text.splitlines():
        found=re.findall(r'\b(?:\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}/\d{1,2}/\d{2,4})\b',line)
        if len(found)>=2 and re.search(r'period|coverage|statement dates|from',line,re.I):coverage=[parse_date(found[0]),parse_date(found[1])];break
    category_rules=[('rent','Housing'),('groc','Groceries'),('market','Groceries'),('electric','Utilities'),('utility','Utilities'),('fuel','Transport'),('restaurant','Dining')]
    for line in text.splitlines():
        m=re.match(r'^\s*(\d{4}[-/]\d{2}[-/]\d{2}|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\s+(.+)$',line)
        if not m:continue
        day,rest=m.groups()
        amounts=list(re.finditer(r'(?<!\w)(\(?-?\$?[\d,]+\.\d{2}\)?)(?:\s*(CR|DR))?',rest,re.I))
        if not amounts:unparsed.append(line[:240]);continue
        # First monetary column is proposed; users see the source line and must verify it.
        amount=amounts[0];description=rest[:amount.start()].strip(' |\t')
        if not description:unparsed.append(line[:240]);continue
        value=amount[1].replace('$','').replace(',','').strip('()')
        try:dollars=abs(float(value))
        except ValueError:unparsed.append(line[:240]);continue
        label=description.lower()
        kind='income' if re.search(r'payroll|salary|deposit|direct dep',label) else 'refund' if re.search(r'refund|reversal',label) else 'card_payment' if re.search(r'card payment|payment received',label) else 'transfer' if 'transfer' in label else 'fee' if 'fee' in label else 'purchase'
        category='Other' if kind not in ['purchase','fee'] else 'Fees' if kind=='fee' else next((cat for word,cat in category_rules if word in label),'Other')
        rows.append({'date':parse_date(day,year),'description':description,'amount':dollars,'kind':kind,'category':category,'account':'Uploaded account','source_line':line[:300]})
    if not rows and re.search(r'budget|monthly plan',text,re.I):
        from .budget_pdf import parse_budget
        try:
            budget=parse_budget('Budget\n'+text,'2000-01')
            return {'schema_version':1,'review_required':True,'review_kind':'budget','records':budget['budget_rows'],'ocr_used':ocr,'message':'Choose the actual budget month and check every extracted amount before continuing.'}
        except ValueError:
            pass
    return {'schema_version':1,'review_required':True,'ocr_used':ocr,'review_kind':'history','records':rows,'coverage_start':coverage[0] if coverage else '', 'coverage_end':coverage[1] if coverage else '', 'unparsed_lines':unparsed,'categories':CATEGORIES,'types':sorted(TYPES),'message':'Review every extracted row, dates, amount columns, income/payment types and coverage. OCR and other-bank layouts may be misread. Add missing rows or remove summary lines before analysis.'}


def analyze_review(payload):
    if payload.get('review_confirmed') is not True:raise ValueError('Confirm that you reviewed all extracted records and coverage.')
    rows=payload.get('review_records')
    if not isinstance(rows,list) or not 1<=len(rows)<=10000:raise ValueError('Review between 1 and 10,000 rows.')
    if payload.get('review_kind')=='budget':
        from .budget_pdf import parse_budget
        lines=['Reviewed monthly budget']
        for row in rows:
            label=str(row.get('description','')).strip()
            if not label or row.get('kind') not in ['income','expense']:raise ValueError('Review every budget label and type.')
            if row['kind']=='income':label='Income - '+label
            lines.append(label+': $'+str(row.get('amount','')))
        result=parse_budget('\n'.join(lines),payload.get('budget_month'))
        if len(result['budget_rows'])!=len(rows):raise ValueError('Remove budget summary totals from the reviewed entries; use individual income and expense lines.')
        for target,row in zip(result['budget_rows'],rows):
            if row.get('category'):
                if row['category'] not in CATEGORIES:raise ValueError('Choose a valid category for each budget entry.')
                target['category']=row['category']
        return result
    import pandas as pd
    result=analyze({'mode':'csv','csv':pd.DataFrame(rows).to_csv(index=False),'start':payload.get('start'),'end':payload.get('end'),'reviewed':True,'synthetic':False})
    result['meta'].update(source='pdf_upload',label='User-reviewed uploaded document',temporary_upload=True,document_reviewed=True)
    return result
