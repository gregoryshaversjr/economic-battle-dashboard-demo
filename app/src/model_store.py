"""Immutable, checksummed model releases from a trusted local training process.

joblib is executable Python serialization. Only load operator-controlled model
directories; checksums detect corruption, not maliciously authored artifacts.
"""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import tempfile

import joblib
import numpy as np
import pandas as pd
import sklearn
import scipy

from .forecasting import (LOOKBACK, HORIZON, FEATURE_SCHEMA_VERSION, feature_names,
                          predict_fitted, validate_daily)

VERSION_PATTERN = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z')


def runtime_versions():
    """Versions that must agree between training and prediction processes."""
    return dict(python='.'.join(platform.python_version_tuple()[:2]),
                sklearn=sklearn.__version__, numpy=np.__version__,
                pandas=pd.__version__, scipy=scipy.__version__, joblib=joblib.__version__)


def _identifier(value, label):
    if not isinstance(value, str) or not VERSION_PATTERN.fullmatch(value):
        raise ValueError(f'{label} must be 1-64 letters, digits, dots, underscores or hyphens')
    return value


def _json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish(root, version, dataset_id, bundle, daily, snapshot, code_revision='unknown'):
    """Atomically publish a new version; existing versions cannot be overwritten."""
    _identifier(version, 'Model version')
    _identifier(dataset_id, 'Dataset ID')
    validate_daily(daily)
    if list(daily.columns) != bundle['categories']:
        raise ValueError('Training categories do not match the fitted model')
    if daily.index[-1].date().isoformat() != bundle['training_end']:
        raise ValueError('Training history must end at the fitted model cutoff')
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    target = root / version
    # Exclusive publication lock also prevents two training processes publishing
    # the same version concurrently. A crash may require removing a stale lock.
    lock = root / f'.{version}.lock'
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    temporary = None
    try:
        os.close(fd)
        if target.exists():
            raise FileExistsError(f'Model version already exists: {version}')
        temporary = Path(tempfile.mkdtemp(prefix=f'.{version}-', dir=root))
        joblib.dump(bundle, temporary / 'model.joblib', compress=3)
        history = daily.tail(LOOKBACK).rename_axis('date').reset_index()
        history['date'] = history['date'].dt.strftime('%Y-%m-%d')
        _json(temporary / 'history.json', history.to_dict(orient='records'))
        _json(temporary / 'analysis.json', snapshot)
        canonical_data = daily.to_csv(index_label='date', float_format='%.8f').encode()
        manifest = dict(
            format_version=1, model_version=version, dataset_id=dataset_id,
            created_at=datetime.now(timezone.utc).isoformat(),
            code_revision=code_revision, runtime=runtime_versions(),
            dataset_sha256=hashlib.sha256(canonical_data).hexdigest(),
            training_start=daily.index[0].date().isoformat(),
            training_end=bundle['training_end'], training_days=len(daily),
            training_examples=bundle['training_examples'],
            categories=bundle['categories'], lookback_days=LOOKBACK,
            horizon_days=HORIZON,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            feature_order=feature_names(bundle['categories']),
            files={name: _hash(temporary / name) for name in ('model.joblib', 'history.json', 'analysis.json')},
        )
        _json(temporary / 'manifest.json', manifest)
        os.rename(temporary, target)
        temporary = None
        return manifest
    finally:
        if temporary is not None:
            shutil.rmtree(temporary)
        lock.unlink(missing_ok=True)


class ModelRelease:
    """One validated, cached model release; prediction never trains estimators."""

    def __init__(self, root, version):
        _identifier(version, 'Model version')
        folder = Path(root) / version
        manifest = json.loads((folder / 'manifest.json').read_text())
        if manifest.get('format_version') != 1 or manifest.get('model_version') != version:
            raise ValueError('Unsupported or mismatched model manifest')
        _identifier(manifest.get('dataset_id'), 'Dataset ID')
        if manifest.get('runtime') != runtime_versions():
            raise ValueError('Model runtime differs from training; use the pinned dependencies and Python version')
        if (manifest.get('feature_schema_version') != FEATURE_SCHEMA_VERSION
                or manifest.get('feature_order') != feature_names(manifest.get('categories', []))):
            raise ValueError('Model feature contract differs from this application')
        expected_files = {'model.joblib', 'history.json', 'analysis.json'}
        if set(manifest.get('files', {})) != expected_files:
            raise ValueError('Model release has an invalid file inventory')
        for name, expected in manifest['files'].items():
            if _hash(folder / name) != expected:
                raise ValueError(f'Model release checksum mismatch: {name}')
        # All paths above are fixed; no user-supplied file paths are deserialized.
        self.bundle = joblib.load(folder / 'model.joblib')
        if (self.bundle.get('format_version') != 1
                or self.bundle.get('categories') != manifest['categories']
                or self.bundle.get('training_end') != manifest['training_end']
                or self.bundle.get('training_examples') != manifest['training_examples']):
            raise ValueError('Fitted model does not match its manifest')
        if manifest.get('lookback_days') != LOOKBACK or manifest.get('horizon_days') != HORIZON:
            raise ValueError('Model feature contract differs from this application')
        self.history = self.daily_frame(json.loads((folder / 'history.json').read_text()))
        if (set(self.history.columns) != set(manifest['categories'])
                or self.history.index[-1].date().isoformat() != manifest['training_end']):
            raise ValueError('Saved feature history does not match training cutoff')
        self.snapshot = json.loads((folder / 'analysis.json').read_text())
        self.manifest = manifest

    @staticmethod
    def daily_frame(rows):
        """Parse a bounded table of daily category totals from JSON."""
        if not isinstance(rows, list) or not LOOKBACK <= len(rows) <= 730:
            raise ValueError(f'Provide {LOOKBACK}-730 continuous daily totals')
        if any(not isinstance(row, dict) or 'date' not in row for row in rows):
            raise ValueError('Each daily totals row requires a date and category amounts')
        if any(not isinstance(row['date'], str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', row['date']) for row in rows):
            raise ValueError('Daily dates must use YYYY-MM-DD')
        columns = set(rows[0])
        if any(set(row) != columns for row in rows):
            raise ValueError('Every daily totals row must have the same categories')
        frame = pd.DataFrame(rows)
        frame.index = pd.to_datetime(frame.pop('date'), format='%Y-%m-%d', errors='raise')
        validate_daily(frame)
        return frame

    def predict(self, payload):
        """Serve this dataset's model with saved or explicitly supplied history."""
        if not isinstance(payload, dict) or set(payload) - {'dataset_id', 'daily_totals'}:
            raise ValueError('Expected dataset_id and optional daily_totals')
        if payload.get('dataset_id') != self.manifest['dataset_id']:
            raise ValueError('Dataset ID does not match the trained model')
        history = self.daily_frame(payload['daily_totals']) if 'daily_totals' in payload else self.history
        predictions, count = predict_fitted(self.bundle, history)
        forecasts = pd.DataFrame(predictions)
        forecasts.loc['Household total'] = forecasts.sum(axis=0)
        forecast_start = history.index[-1] + pd.Timedelta(days=1)
        rows = forecasts.rename_axis('category').reset_index().to_dict(orient='records')
        return dict(schema_version=1, model_version=self.manifest['model_version'],
                    dataset_id=self.manifest['dataset_id'], training_end=self.manifest['training_end'],
                    forecast_start=forecast_start.date().isoformat(),
                    forecast_end=(forecast_start + pd.Timedelta(days=HORIZON - 1)).date().isoformat(),
                    training_examples=count, forecasts=rows)
