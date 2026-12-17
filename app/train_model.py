"""Offline training/evaluation and immutable release publication. Never called by the API."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

import pandas as pd

from src.demo import synthetic
from src.forecasting import evaluate, train_models, validate_daily
from src.model_store import publish
from src.service import analyze, records
from src.transactions import daily_expenses


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--demo', action='store_true', help='Train only on generated fictional data')
    source.add_argument('--daily-csv', type=Path, help='date column and complete daily category totals')
    parser.add_argument('--model-dir', type=Path, default=Path('models'))
    parser.add_argument('--version', required=True, help='A new immutable release name')
    parser.add_argument('--dataset-id', required=True, help='Explicit household/dataset scope for inference')
    args = parser.parse_args()
    if args.demo:
        daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
        snapshot = analyze({'mode': 'demo'})
    else:
        daily = pd.read_csv(args.daily_csv)
        daily.index = pd.to_datetime(daily.pop('date'), format='%Y-%m-%d', errors='raise')
        validate_daily(daily)
        scores, errors, audit, future, count = evaluate(daily)
        snapshot = dict(schema_version=1, meta=dict(source='daily_csv', synthetic=False,
            label='Offline daily totals', coverage_start=daily.index[0].date().isoformat(),
            coverage_end=daily.index[-1].date().isoformat(), covered_days=len(daily),
            transaction_count=0, training_examples=count, test_windows=len(audit),
            gross_expenses=float(daily.to_numpy().sum()),
            limitations=['Daily totals require complete coverage; transaction details are not included.']),
            transactions=[], metrics=records(scores), errors=records(errors), audit=records(audit),
            forecasts=records(future.rename_axis('category').reset_index()))
    bundle = train_models(daily)
    # The code revision identifies the training source, not an API request.
    revision = os.environ.get('GITHUB_SHA') or os.environ.get('CODE_REVISION')
    if not revision and shutil.which('git'):
        result = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True, check=False)
        revision = result.stdout.strip() if result.returncode == 0 else 'uncommitted-workspace'
    revision = revision or 'uncommitted-workspace'
    manifest = publish(args.model_dir, args.version, args.dataset_id, bundle, daily, snapshot, revision)
    print(json.dumps(dict(model_version=manifest['model_version'], dataset_id=manifest['dataset_id'],
                         dataset_sha256=manifest['dataset_sha256'], training_end=manifest['training_end']), indent=2))


if __name__ == '__main__':
    main()
