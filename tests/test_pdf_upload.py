import base64,json
from io import BytesIO
from pathlib import Path
from hosted_app import create_app
from src.database import latest_result
FIX=Path(__file__).parent/'fixtures/pdf'
def call(app,files,confirmed=True,origin=None,budget_month=None):
 raw=json.dumps({'confirmed':confirmed,'files':files,'budget_month':budget_month}).encode();result={}
 env={'PATH_INFO':'/api/pdf','REQUEST_METHOD':'POST','CONTENT_TYPE':'application/json','CONTENT_LENGTH':str(len(raw)),'wsgi.input':BytesIO(raw),'wsgi.url_scheme':'https','HTTP_HOST':'test.example'}
 if origin:env['HTTP_ORIGIN']=origin
 def start(s,h):result['status']=int(s.split()[0])
 result['body']=json.loads(b''.join(app(env,start)));return result
def item(p):return {'data':base64.b64encode(p.read_bytes()).decode()}
def test_created_pdfs_and_isolation(tmp_path):
 app=create_app(tmp_path/'demo.db');files=[item(p) for p in sorted(FIX.glob('FICTIONAL_2026_*.pdf'))];assert len(files)==4
 a=call(app,files);assert a['status']==200,a
 assert a['body']['meta']['gross_expenses']==7920
 assert a['body']['meta']['covered_days']==120
 assert a['body']['meta']['transaction_count']==28
 assert latest_result(tmp_path/'demo.db')['meta']['source']=='demo'
 assert call(app,[files[0],files[0]])['status']==422
 assert call(app,files,False)['status']==422
 assert call(app,files,origin='https://evil.example')['status']==403
 assert call(app,[files[0]])['status']==422

def test_bad_and_generic_pdfs(tmp_path):
 app=create_app(tmp_path/'demo.db')
 a=call(app,[item(FIX/'FICTIONAL_INCORRECT_TOTAL.pdf')]);assert a['status']==422 and 'totals' in a['body']['error']
 a=call(app,[item(FIX/'FICTIONAL_BUDGET_SUMMARY.pdf')]);assert a['status']==200 and a['body']['review_required']
 for data in ['not-base64',base64.b64encode(b'not pdf').decode()]:assert call(app,[{'data':data}])['status']==422

def test_public_form(tmp_path):
 app=create_app(tmp_path/'demo.db');body=b''.join(app({'PATH_INFO':'/import.html','REQUEST_METHOD':'GET'},lambda s,h:None))
 assert b'pdf-form' in body and b'analysis-form' not in body and b'temporary processing' in body


def test_personal_budget_pdf_uses_own_amounts(tmp_path):
 app=create_app(tmp_path/'demo.db')
 a=call(app,[item(FIX/'FICTIONAL_BUDGET_SUMMARY.pdf')],budget_month='2026-04')
 assert a['status']==200,a
 r=a['body'];assert r['meta']['source']=='budget_pdf'
 assert r['meta']['gross_expenses']==1980
 assert r['meta']['income']==4000 and r['meta']['remaining']==2020
 assert r['transactions']==[] and r['metrics']==[]
 assert len(r['budget_rows'])==7
 assert latest_result(tmp_path/'demo.db')['meta']['source']=='demo'


def test_general_budget_validation():
 from src.budget_pdf import parse_budget
 import pytest
 r=parse_budget('My Budget\nIncome 6000\nRent 2000\nGroceries 500\nTotal spending 2500','2026-05')
 assert r['meta']['gross_expenses']==2500 and r['meta']['remaining']==3500
 for text in ['Budget\nRent: 500\nTotal expenses: 600','Weekly Budget\nRent: 500','Budget\nRent: 500\nRent: 600','Budget with no amounts']:
  with pytest.raises(ValueError):parse_budget(text,'2026-05')


def test_dated_budget_history_enables_models():
 from src.budget_pdf import parse_budget
 import pandas as pd
 rows=['Fictional Budget history','Coverage: 2026-01-01 to 2026-04-30']
 for day in pd.date_range('2026-01-01','2026-04-30'):
  rows.append(f'{day.date()} | Grocery test {day.day} | 10.00 | purchase | Groceries')
 result=parse_budget('\n'.join(rows),None)
 assert result['meta']['source']=='pdf_upload'
 assert result['meta']['gross_expenses']==1200
 assert len(result['transactions'])==120
 assert result['meta']['test_windows']==3
 assert {r['model'] for r in result['metrics']}=={'Recent average','Linear regression','Random forest'}
 assert all(abs(r['Recent average']-140)<1e-8 for r in result['forecasts'] if r['category'] in ['Groceries','Household total'])
