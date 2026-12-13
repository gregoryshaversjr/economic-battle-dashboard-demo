"""Explicit normalized schema; amounts are magnitudes, types determine meaning."""
import numpy as np
import pandas as pd

TYPES = {'purchase', 'fee', 'income', 'transfer', 'card_payment', 'withdrawal', 'refund'}
CATEGORIES = ['Housing', 'Utilities', 'Groceries', 'Transport', 'Dining', 'Other', 'Fees', 'Insurance', 'Business', 'Donations', 'Travel & Vacation', 'Shopping', 'Pet Services', 'Auto Loan', 'Mortgage', 'Pool Loan', 'Taxes']
# Load user-created local categories; public hosted containers have no local data.
from pathlib import Path
import json
_custom_path=Path(__file__).resolve().parents[2]/'data/local/custom_categories.json'
if _custom_path.exists():
    for _name in json.loads(_custom_path.read_text()):
        if isinstance(_name,str) and _name not in CATEGORIES:CATEGORIES.append(_name)
RULES = [('rent', 'Housing'), ('electric', 'Utilities'), ('grocery', 'Groceries'),
         ('fuel', 'Transport'), ('restaurant', 'Dining')]


def suggest(frame):
    out = frame.copy()
    out['category'] = out.get('category', pd.Series('', index=out.index)).fillna('')
    for i, row in out.iterrows():
        if row['category']:
            continue
        if row.get('kind') == 'fee':
            out.at[i, 'category'] = 'Fees'
        elif row.get('kind') not in {'purchase', 'refund'}:
            out.at[i, 'category'] = 'Other'
        else:
            out.at[i, 'category'] = next((cat for word, cat in RULES
                if word in str(row['description']).lower()), 'REVIEW')
    return out


def validate(frame):
    required = ['date', 'description', 'amount', 'account', 'kind', 'category']
    missing = set(required) - set(frame.columns)
    if missing:
        raise ValueError(f'Missing columns: {sorted(missing)}')
    out = frame[required].copy()
    out['date'] = pd.to_datetime(out.date, format='%Y-%m-%d', errors='coerce')
    out['amount'] = pd.to_numeric(out.amount, errors='coerce')
    errors = []
    if out.empty:
        errors.append('No transactions')
    if out.date.isna().any():
        errors.append('Dates must be YYYY-MM-DD')
    if (~np.isfinite(out.amount) | (out.amount < 0)).any():
        errors.append('Amounts must be finite, nonnegative magnitudes')
    if not out.kind.isin(TYPES).all():
        errors.append('Unknown transaction kind')
    if not out.category.isin(CATEGORIES).all():
        errors.append('Review every unresolved category')
    for col in ['description', 'account']:
        if out[col].isna().any() or out[col].astype(str).str.strip().eq('').any():
            errors.append(f'{col} cannot be empty')
    if out.duplicated(['date', 'description', 'amount', 'account', 'kind']).any():
        errors.append('Possible duplicate rows: reconcile or distinguish legitimate repeats')
    if errors:
        raise ValueError('; '.join(errors))
    return out.sort_values('date').reset_index(drop=True)


def daily_expenses(frame, start, end):
    """Caller attests complete, continuous coverage for every account in this period."""
    frame = validate(frame)
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    if start > end:
        raise ValueError('Coverage start must precede end')
    dates = pd.date_range(start, end, freq='D')
    expenses = frame[frame.kind.isin(['purchase', 'fee']) & frame.date.between(start, end)]
    return (expenses.pivot_table(index='date', columns='category', values='amount', aggfunc='sum')
            .reindex(index=dates, columns=CATEGORIES).fillna(0).astype(float))
