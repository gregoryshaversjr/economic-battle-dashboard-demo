import base64,gzip,json
from pathlib import Path
import pandas as pd
import pytest
import hosted_app
from src.service import analyze
from test_hosted_app import call

@pytest.fixture
def seed(tmp_path):
 dates=pd.date_range('2026-01-01','2026-04-30')
 frame=pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'),description='Purchase '+str(i),amount=10,account='TEST',kind='purchase',category='Groceries') for i,d in enumerate(dates)])
 result=analyze(dict(mode='csv',csv=frame.to_csv(index=False),reviewed=True,start='2026-01-01',end='2026-04-30'))
 result['meta']['source']='real_statement_pipeline'
 obj=dict(version=1,meta=result['meta'],lookups=dict(kind=['purchase'],account=['TEST'],category=['Groceries']),categories=['Groceries'],rows=[[i,1000,0,0,0] for i in range(120)])
 path=tmp_path/'household-study.b64'
 def write(data):path.write_bytes(base64.b64encode(gzip.compress(json.dumps(data).encode())))
 write(obj);return path,obj,write

def test_private_snapshot_loads_and_restarts(seed,monkeypatch,tmp_path):
 path,obj,write=seed;monkeypatch.setenv('HOUSEHOLD_SNAPSHOT_PATH',str(path))
 app=hosted_app.create_app(tmp_path/'demo.db');result=json.loads(call(app,'/api/runs/latest')['body'])
 assert result['meta']['synthetic'] is False and result['meta']['transaction_count']==120
 assert result['meta']['gross_expenses']==1200 and result['meta']['source']=='real_statement_pipeline'
 assert next(r for r in result['forecasts'] if r['category']=='Household total')['Random forest']==140
 assert not (tmp_path/'demo.db').exists()
 other=hosted_app.create_app(tmp_path/'new.db');assert call(app,'/api/runs/latest')['body']==call(other,'/api/runs/latest')['body']

def test_private_pages_never_bootstrap_fictional_data(seed,monkeypatch,tmp_path):
 monkeypatch.setenv('HOUSEHOLD_SNAPSHOT_PATH',str(seed[0]));app=hosted_app.create_app(tmp_path/'demo.db')
 js=call(app,'/demo-data.js')['body'];assert b'real_statement_pipeline' in js and b'1200' in js
 page=call(app,'/import.html')['body'];assert b'id="run-demo"' not in page and b'visibility:hidden' not in page
 assert call(app,'/demo-transactions.csv')['status']=='404 Not Found'
 assert call(app,'/api/analyze','POST',{'mode':'demo'})['status']=='403 Forbidden'
 for path in ['/etc/secrets/household-study.b64','/household-study.b64','/../household-study.b64']:
  assert call(app,path)['status']=='404 Not Found'

def test_corrupt_seed_blocks_startup(seed,monkeypatch,tmp_path):
 path,obj,write=seed;path.write_text('invalid');monkeypatch.setenv('HOUSEHOLD_SNAPSHOT_PATH',str(path))
 with pytest.raises(Exception):hosted_app.create_app(tmp_path/'demo.db')
 assert not (tmp_path/'demo.db').exists()

@pytest.mark.parametrize('change',['total','date','negative','classification'])
def test_seed_integrity_checks(seed,change):
 path,obj,write=seed
 if change=='total':obj['meta']['gross_expenses']=999
 elif change=='date':obj['rows'][0][0]=999
 elif change=='negative':obj['rows'][0][1]=-1
 else:obj['lookups']['kind'][0]='unknown'
 write(obj)
 with pytest.raises(ValueError):hosted_app.load_household_snapshot(path)

def test_saved_study_is_not_refit_on_host(seed,monkeypatch):
 path,obj,write=seed
 verified=hosted_app.load_household_snapshot(path)
 obj['version']=2;obj['results']={k:verified[k] for k in ['metrics','errors','audit','forecasts']};write(obj)
 def no_refit(*args,**kwargs):raise AssertionError('Saved study must not be recalculated')
 monkeypatch.setattr('src.forecasting.evaluate',no_refit)
 actual=hosted_app.load_household_snapshot(path)
 for key in ['metrics','errors','audit','forecasts']:assert actual[key]==verified[key]
 assert actual['meta']['result_basis'].startswith('Verified saved')

def test_saved_forecasts_must_sum_to_household(seed):
 path,obj,write=seed;verified=hosted_app.load_household_snapshot(path)
 obj['version']=2;obj['results']={k:verified[k] for k in ['metrics','errors','audit','forecasts']}
 obj['results']['forecasts'][-1]['Random forest']+=1;write(obj)
 with pytest.raises(ValueError,match='does not match'):hosted_app.load_household_snapshot(path)
