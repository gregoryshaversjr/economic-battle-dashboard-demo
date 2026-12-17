from src.transactions import CATEGORIES
from io import BytesIO
import numpy as np
import pandas as pd
import pytest
from reportlab.pdfgen.canvas import Canvas
from src.demo import synthetic
from src.transactions import validate, suggest, daily_expenses
from src.ingestion import read_pdf
from src.forecasting import features, training_origins, predict, evaluate, metrics
from src.forecasting import linear_diagnostics


def test_transaction_guards():
    data = synthetic().head(3)
    for amount in [-1, float('inf'), 'bad']:
        bad = data.astype({"amount": object}).copy()
        bad.loc[0, 'amount'] = amount
        with pytest.raises(ValueError):
            validate(bad)
    bad = data.copy()
    bad.loc[0, 'date'] = 'not-a-date'
    with pytest.raises(ValueError):
        validate(bad)
    with pytest.raises(ValueError, match='duplicate'):
        validate(pd.concat([data, data]))
    bad = data.copy()
    bad.loc[0, 'kind'] = 'mystery'
    with pytest.raises(ValueError):
        validate(bad)


def test_uncertain_category_needs_review():
    row = pd.DataFrame([dict(date='2026-01-01', description='Unknown merchant',
                             amount=10, kind='purchase', account='DEMO')])
    with pytest.raises(ValueError, match='category'):
        validate(suggest(row))


def test_payments_and_transfers_not_double_counted():
    rows = pd.DataFrame([dict(date='2026-01-01', description=kind, amount=100,
                             kind=kind, account='A', category='Other')
                         for kind in ['purchase','card_payment','transfer','income','refund','withdrawal','fee']])
    daily = daily_expenses(rows, '2026-01-01', '2026-01-03')
    assert daily.to_numpy().sum() == 200
    assert daily.iloc[1:].to_numpy().sum() == 0


def test_pdf_roundtrip_and_unsupported():
    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(40, 750, 'SYNTHETIC STATEMENT')
    canvas.drawString(40, 730, '2026-01-01 | Grocery demo | 42.00 | purchase | BANK')
    canvas.save()
    rows, unmatched = read_pdf(buffer.getvalue())
    assert len(rows) == 1
    assert float(rows.iloc[0].amount) == 42
    assert 'SYNTHETIC STATEMENT' in unmatched.line.tolist()
    assert validate(suggest(rows)).iloc[0].category == 'Groceries'
    buffer = BytesIO()
    canvas = Canvas(buffer)
    canvas.drawString(40, 750, 'Unsupported bank layout')
    canvas.save()
    with pytest.raises(ValueError, match='No supported rows'):
        read_pdf(buffer.getvalue())


def test_future_changes_cannot_change_prediction_or_features():
    daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
    altered = daily.copy()
    altered.iloc[160:] += 100000
    assert np.array_equal(features(daily, 160), features(altered, 160))
    before, _ = predict(daily, 160)
    after, _ = predict(altered, 160)
    for model in before:
        np.testing.assert_allclose(before[model], after[model])
    assert max(training_origins(160)) + 14 == 160


def test_metrics_and_baseline():
    assert metrics(np.array([-3, 4])) == {'MAE':3.5,'RMSE':np.sqrt(12.5),'Bias':.5}
    daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
    predicted, count = predict(daily, 160)
    np.testing.assert_allclose(predicted['Recent average'], daily.iloc[146:160].sum())
    assert count == 119


def test_linear_diagnostics_redundancy_and_future_isolation():
    daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
    daily['Zero category'] = 0.0
    original = daily.copy()
    altered = daily.copy()
    altered.iloc[160:] += 100000
    diagnosis = linear_diagnostics(daily, 160)
    assert diagnosis == linear_diagnostics(altered, 160)
    assert diagnosis['training_examples'] == 119
    assert diagnosis['feature_count'] == 6
    assert diagnosis['centered_rank'] == 3
    assert diagnosis['constant_features'] >= 3
    assert diagnosis['rank_deficient']
    pd.testing.assert_frame_equal(daily, original)


def test_evaluation_accounting_and_boundaries():
    daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
    scores, errors, audit, future, count = evaluate(daily)
    origins = pd.to_datetime(audit.origin)
    assert (origins.diff().dropna().dt.days >= 14).all()
    assert (pd.to_datetime(audit.last_training_target_end) < origins).all()
    for (_, _), group in errors.groupby(['origin','model']):
        total = group[group.category == 'Household total'].iloc[0]
        cats = group[group.category != 'Household total']
        assert total.actual == pytest.approx(cats.actual.sum())
        assert total.predicted == pytest.approx(cats.predicted.sum())
    assert len(scores) == 3 * (len(CATEGORIES) + 1)
    assert count == 232
    assert (future >= 0).all().all()
    with pytest.raises(ValueError):
        evaluate(daily.iloc[:100])

# Append to tests/test_pipeline.py (NumPy, pandas, predict are already imported).
# These are behavioral regression checks for the authorized OLS-only revision.


def _two_category_forecast_fixture():
    rng = np.random.default_rng(731)
    day = np.arange(120)
    return pd.DataFrame(
        {
            'Insurance': np.round(rng.gamma(2, 12, 120) + 25 * (day % 31 == 0), 2),
            'Fees': np.round(rng.gamma(1.3, 3, 120) + 9 * (day % 17 == 0), 2),
        },
        index=pd.date_range('2026-01-01', periods=120),
    )


def test_linear_prediction_isolated_from_other_category_history():
    daily = _two_category_forecast_fixture()
    altered = daily.copy()
    day = np.arange(len(daily))
    altered['Fees'] = np.round(daily.Fees.to_numpy() * (1 + day / 9) + 100 * (day % 11 == 0), 2)

    before, _ = predict(daily, 100)
    after, _ = predict(altered, 100)

    # Insurance history and calendar are identical, despite substantially changed fees.
    assert after['Linear regression']['Insurance'] == pytest.approx(
        before['Linear regression']['Insurance'], abs=1e-8
    )
    assert abs(after['Linear regression']['Fees'] - before['Linear regression']['Fees']) > 1



def test_linear_diagnostics_counts_constant_decimal_features():
    daily = pd.DataFrame(
        {'Fixed': [0.10] * 120, 'Zero': [0.0] * 120},
        index=pd.date_range('2026-01-01', periods=120),
    )
    diagnosis = linear_diagnostics(daily, 100)
    assert diagnosis['feature_count'] == 6
    assert diagnosis['centered_rank'] == 3
    assert diagnosis['constant_features'] == 6
    assert diagnosis['rank_deficient']
