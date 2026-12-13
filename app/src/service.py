"""Versioned in-memory contract between the custom frontend and Python analytics."""
from io import StringIO
from datetime import date
import pandas as pd
from .demo import synthetic
from .transactions import validate, daily_expenses
from .forecasting import evaluate, HORIZON

MAX_DAYS = 730
MAX_ROWS = 10000


def records(frame):
    # pandas serializes dates and native numerical types without NaN/Infinity.
    import json
    return json.loads(frame.to_json(orient='records', date_format='iso'))


def analyze(payload):
    if not isinstance(payload, dict):
        raise ValueError('Expected a JSON object')
    mode = payload.get('mode')
    if mode == 'demo':
        frame = synthetic()
        start, end = pd.Timestamp('2026-01-01'), pd.Timestamp('2026-09-30')
        label, is_synthetic = 'Synthetic demo', True
    elif mode == 'csv':
        if payload.get('reviewed') is not True:
            raise ValueError('Confirm transaction review and complete shared account coverage')
        csv = payload.get('csv')
        if not isinstance(csv, str) or not csv.strip():
            raise ValueError('Select a nonempty normalized CSV file')
        try:
            frame = pd.read_csv(StringIO(csv), dtype=str)
        except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError) as exc:
            raise ValueError('CSV could not be read; use the documented normalized columns') from exc
        try:
            start = pd.Timestamp(date.fromisoformat(payload['start']))
            end = pd.Timestamp(date.fromisoformat(payload['end']))
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError('Provide valid YYYY-MM-DD coverage start and end dates') from exc
        is_synthetic = payload.get('synthetic') is True
        label = 'Synthetic CSV' if is_synthetic else 'User-provided data — not independently verified'
    else:
        raise ValueError('Choose demo or csv mode')
    if not 1 <= len(frame) <= MAX_ROWS:
        raise ValueError(f'Provide between 1 and {MAX_ROWS} transactions')
    if not 113 <= (end - start).days + 1 <= MAX_DAYS:
        raise ValueError(f'Choose 113–{MAX_DAYS} complete covered days for evaluation')
    frame = validate(frame)
    outside = int((~frame.date.between(start, end)).sum())
    frame = frame[frame.date.between(start, end)].copy()
    if frame.empty:
        raise ValueError('No transactions fall inside the selected coverage period')
    daily = daily_expenses(frame, start, end)
    scores, errors, audit, future, training = evaluate(daily)
    transactions = frame.copy()
    transactions['date'] = transactions.date.dt.strftime('%Y-%m-%d')
    return {
        'schema_version': 1,
        'meta': {
            'source': mode, 'label': label, 'synthetic': is_synthetic,
            'coverage_start': start.date().isoformat(), 'coverage_end': end.date().isoformat(),
            'forecast_start': (end + pd.Timedelta(days=1)).date().isoformat(),
            'forecast_end': (end + pd.Timedelta(days=HORIZON)).date().isoformat(),
            'covered_days': len(daily), 'transaction_count': len(frame),
            'excluded_outside_coverage': outside,
            'gross_expenses': float(daily.to_numpy().sum()), 'test_windows': len(audit),
            'training_examples': training,
            'limitations': ['Training labels overlap and are correlated.',
                            'Gross purchases plus fees; not a cash-balance forecast.',
                            'Account completeness and classifications require manual verification.'],
        },
        'transactions': records(transactions), 'metrics': records(scores),
        'errors': records(errors), 'audit': records(audit),
        'forecasts': records(future.rename_axis('category').reset_index()),
    }
