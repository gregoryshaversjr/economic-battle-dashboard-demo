"""Fictional scenario, seed 42; never an estimate of this user's finances."""
import numpy as np
import pandas as pd


def synthetic():
    rng = np.random.default_rng(42)
    rows = []
    for date in pd.date_range('2026-01-01', '2026-09-30'):
        entries = [('Grocery demo', round(float(rng.uniform(15, 60)), 2), 'purchase', 'Groceries')]
        if date.day == 2:
            entries.append(('Rent demo', 1200, 'purchase', 'Housing'))
        if date.day == 8:
            entries.append(('Electric demo', 175, 'purchase', 'Utilities'))
        if date.day in [1, 15]:
            entries.append(('Salary demo', 2500, 'income', 'Other'))
        if date.day_of_week == 4:
            entries.append(('Restaurant demo', round(float(rng.uniform(20, 90)), 2), 'purchase', 'Dining'))
        for description, amount, kind, category in entries:
            rows.append(dict(date=date.strftime('%Y-%m-%d'), description=description,
                             amount=amount, kind=kind, account='DEMO_BANK', category=category))
    return pd.DataFrame(rows)
