from src.transactions import CATEGORIES
"""Contract checks exercise actual forecasting, not fabricated model outputs."""
import json
import pandas as pd
import pytest
from src.service import analyze
from src.demo import synthetic


@pytest.fixture(scope='module')
def result():
    return analyze({'mode': 'demo'})


def test_demo_contract_and_totals(result):
    assert result['schema_version'] == 1
    assert result['meta']['synthetic'] is True
    assert result['meta']['transaction_count'] == 348
    assert result['meta']['training_examples'] == 232
    assert result['meta']['forecast_start'] == '2026-10-01'
    assert result['meta']['forecast_end'] == '2026-10-14'
    assert len(result['metrics']) == 3 * (len(CATEGORIES) + 1)
    assert len(result['audit']) == 6
    json.dumps(result, allow_nan=False)
    total = next(row for row in result['forecasts'] if row['category'] == 'Household total')
    categories = [row for row in result['forecasts'] if row['category'] != 'Household total']
    for model in ['Recent average', 'Linear regression', 'Random forest']:
        assert total[model] == pytest.approx(sum(row[model] for row in categories))
    assert all(row['date'].count('-') == 2 for row in result['transactions'])


def test_shifted_csv_updates_dates_and_provenance():
    frame = synthetic()
    frame['date'] = (pd.to_datetime(frame.date) + pd.Timedelta(days=31)).dt.strftime('%Y-%m-%d')
    result = analyze({'mode':'csv', 'csv':frame.to_csv(index=False), 'start':'2026-02-01',
                      'end':'2026-10-31', 'reviewed':True, 'synthetic':True})
    assert result['meta']['coverage_start'] == '2026-02-01'
    assert result['meta']['forecast_start'] == '2026-11-01'
    assert result['meta']['forecast_end'] == '2026-11-14'
    assert result['meta']['label'] == 'Synthetic CSV'
    assert result['transactions'][0]['date'] == '2026-02-01'


@pytest.mark.parametrize('payload', [[], {'mode':'unknown'}, {'mode':'csv','reviewed':False},
    {'mode':'csv','reviewed':True,'csv':'','start':'bad'},
    {'mode':'csv','reviewed':True,'csv':'x\n1','start':'2026-01-01','end':'2026-01-10'},
    {'mode':'csv','reviewed':True,'csv':'x\n1','start':'bad','end':'2026-09-30'},
    {'mode':'csv','reviewed':True,'csv':'x\n1','start':'2026-01-01','end':'2026-09-30'}])
def test_invalid_inputs_rejected(payload):
    with pytest.raises(ValueError):
        analyze(payload)


def test_duplicate_csv_is_blocked():
    frame = synthetic()
    frame = pd.concat([frame, frame.head(1)])
    with pytest.raises(ValueError, match='duplicate'):
        analyze({'mode':'csv','csv':frame.to_csv(index=False), 'start':'2026-01-01',
                 'end':'2026-09-30','reviewed':True})
