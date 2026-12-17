import json
import sys
from types import SimpleNamespace
import pandas as pd
import pytest
from src import local_review
from src.real_preparation import apply_category_confirmations,prepare,daily_table

def test_review_rejects_unconfirmed_or_unknown_source(monkeypatch):
    monkeypatch.setattr(local_review,'listing',lambda:{'rows':[]})
    with pytest.raises(ValueError):local_review.save({'edits':['missing'],'category':'Shopping','confirmed':True},None)
    with pytest.raises(ValueError):local_review.save({'edits':[],'category':'Shopping','confirmed':True},None)

def test_review_type_correction_excludes_payment_from_spending():
    raw=pd.DataFrame([dict(source_id='a',date='2026-01-02',signed_cents=-10000,bank='Bank of America',account='test',description='UNKNOWN',section='other')])
    frame=prepare(raw)
    result=apply_category_confirmations(frame,[dict(source_id='a',date='2026-01-02',signed_cents=-10000,category='Shopping',kind='card_payment',detail='Confirmed card payment',confirmed_by='user')])
    assert result.iloc[0].kind=='card_payment' and not result.iloc[0].needs_review
    assert daily_table(result,pd.Timestamp('2026-01-01'),pd.Timestamp('2026-01-03')).to_numpy().sum()==0

def test_failed_recalculation_restores_confirmations_and_categories(monkeypatch,tmp_path):
    data=tmp_path/'data';data.mkdir();path=data/'category_confirmations.json';path.write_text('[]');custom=tmp_path/'custom.json'
    monkeypatch.setattr(local_review,'DATA',data);monkeypatch.setattr(local_review,'CUSTOM',custom)
    monkeypatch.setattr(local_review,'listing',lambda:{'rows':[dict(source_id='a',date='2026-01-02',signed_cents=-100,kind='purchase')]})
    def fail(*args):raise ValueError('deliberate test failure')
    # The public repo omits the private course-analysis command. Inject only
    # the recalculation dependency exercised by this rollback unit test.
    monkeypatch.setitem(sys.modules,'run_real_analysis',SimpleNamespace(run=fail))
    before=list(local_review.CATEGORIES)
    with pytest.raises(ValueError,match='deliberate test failure'):local_review.save(dict(edits=['a'],category='Test Category',confirmed=True),None)
    assert path.read_text()=='[]' and not custom.exists() and local_review.CATEGORIES==before

def test_regular_companies_groups_timing_without_claiming_due_dates():
    rows=[dict(description='EXAMPLE INSURER DES:PREMIUM ID:'+str(i),account='a',kind='purchase',date=d,amount='100',source_id=str(i)) for i,d in enumerate(['2026-04-30','2026-05-29','2026-06-30'])]
    result=local_review.regular_companies(rows)
    assert len(result)==1 and result[0]['name']=='EXAMPLE INSURER'
    assert len(result[0]['source_ids'])==3 and 'similar posting timing' in result[0]['evidence'][0]
    assert 'due_date' not in result[0]
    assert local_review.regular_companies(rows[:2])==[]
