"""Behavioral checks for persisted models, dataset boundaries and prediction-only serving."""
from copy import deepcopy
from io import BytesIO
import json
import shutil

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.preprocessing import StandardScaler

import inference_app
from src import forecasting, model_store
from src.demo import synthetic
from src.forecasting import train_models, predict, predict_fitted
from src.model_store import ModelRelease, publish
from src.service import analyze
from src.transactions import daily_expenses


@pytest.fixture(scope='module')
def release_data(tmp_path_factory):
    root = tmp_path_factory.mktemp('models')
    daily = daily_expenses(synthetic(), '2026-01-01', '2026-09-30')
    bundle = train_models(daily)
    snapshot = analyze({'mode': 'demo'})
    manifest = publish(root, 'test-v1', 'synthetic-demo', bundle, daily, snapshot, 'test-revision')
    return root, daily, bundle, snapshot, manifest


def wsgi(app, route, payload=None, method=None, content_type='application/json', origin=None, raw=None):
    data = raw if raw is not None else (json.dumps(payload).encode() if payload is not None else b'')
    env = dict(PATH_INFO=route, REQUEST_METHOD=method or ('POST' if payload is not None or raw is not None else 'GET'),
               CONTENT_LENGTH=str(len(data)), CONTENT_TYPE=content_type,
               HTTP_HOST='localhost', **{'wsgi.url_scheme': 'http', 'wsgi.input': BytesIO(data)})
    if origin:
        env['HTTP_ORIGIN'] = origin
    result = {}
    def start(status, headers):
        result.update(status=status, headers=dict(headers))
    result['body'] = b''.join(app(env, start))
    return result


def test_saved_predictions_match_offline_and_record_provenance(release_data):
    root, daily, bundle, snapshot, manifest = release_data
    loaded = ModelRelease(root, 'test-v1')
    expected, count = predict(daily, len(daily))
    actual = loaded.predict({'dataset_id': 'synthetic-demo'})
    by_category = {r['category']: r for r in actual['forecasts']}
    for name in expected:
        for category, value in expected[name].items():
            assert by_category[category][name] == pytest.approx(value, abs=1e-8)
        assert by_category['Household total'][name] == pytest.approx(expected[name].sum())
    assert count == actual['training_examples'] == 232
    assert actual['forecast_start'] == '2026-10-01'
    assert actual['forecast_end'] == '2026-10-14'
    assert manifest['code_revision'] == 'test-revision'
    assert manifest['training_end'] == '2026-09-30'
    assert len(manifest['dataset_sha256']) == 64
    assert len(manifest['feature_order']) == 3 * len(bundle['categories']) + 3
    assert set(manifest['files']) == {'model.joblib', 'history.json', 'analysis.json'}


def test_loading_startup_and_all_prediction_routes_never_fit(release_data, monkeypatch):
    root, *_ = release_data
    def forbidden(*args, **kwargs):
        raise AssertionError('Serving attempted to fit or reload a model')
    for cls in [RandomForestRegressor, LinearRegression, StandardScaler]:
        monkeypatch.setattr(cls, 'fit', forbidden)
    monkeypatch.setattr(forecasting, 'train_models', forbidden)
    app = inference_app.create_app(root, 'test-v1')
    # Once loaded, requests must not even deserialize the release again.
    monkeypatch.setattr(model_store.joblib, 'load', forbidden)
    for _ in range(2):
        assert wsgi(app, '/api/predict', {'dataset_id': 'synthetic-demo'})['status'] == '200 OK'
        assert wsgi(app, '/api/analyze', {'mode': 'demo'})['status'] == '200 OK'
        assert wsgi(app, '/api/runs/latest')['status'] == '200 OK'
        assert wsgi(app, '/api/ready')['status'] == '200 OK'
    assert wsgi(app, '/', method='GET')['status'] == '200 OK'


def test_history_reordered_categories_and_future_window(release_data):
    root, daily, bundle, *_ = release_data
    loaded = ModelRelease(root, 'test-v1')
    rows = json.loads((root / 'test-v1/history.json').read_text())
    reordered = [{key: row[key] for key in reversed(row)} for row in rows]
    assert loaded.predict({'dataset_id': 'synthetic-demo', 'daily_totals': reordered}) == loaded.predict({'dataset_id': 'synthetic-demo'})
    shifted = deepcopy(rows)
    for row in shifted:
        row['date'] = (pd.Timestamp(row['date']) + pd.Timedelta(days=14)).date().isoformat()
    result = loaded.predict({'dataset_id': 'synthetic-demo', 'daily_totals': shifted})
    assert result['forecast_start'] == '2026-10-15'


@pytest.mark.parametrize('change', ['short', 'gap', 'order', 'missing-category', 'unknown-category', 'negative', 'nan', 'boolean', 'string', 'old-date', 'timestamp'])
def test_invalid_prediction_history_is_rejected(release_data, change):
    root, *_ = release_data
    release = ModelRelease(root, 'test-v1')
    rows = json.loads((root / 'test-v1/history.json').read_text())
    category = release.manifest['categories'][0]
    if change == 'short': rows = rows[:27]
    elif change == 'gap': rows[5]['date'] = rows[4]['date']
    elif change == 'order': rows.reverse()
    elif change == 'missing-category': rows[0].pop(category)
    elif change == 'unknown-category':
        for row in rows: row['Untrained'] = row.pop(category)
    elif change == 'negative': rows[0][category] = -1
    elif change == 'nan': rows[0][category] = float('nan')
    elif change == 'boolean':
        for row in rows: row[category] = True
    elif change == 'string': rows[0][category] = 'not-an-amount'
    elif change == 'old-date':
        for row in rows: row['date'] = (pd.Timestamp(row['date']) - pd.Timedelta(days=14)).date().isoformat()
    elif change == 'timestamp': rows[0]['date'] += 'T00:00:00Z'
    with pytest.raises(ValueError):
        release.predict({'dataset_id': 'synthetic-demo', 'daily_totals': rows})


@pytest.mark.parametrize('payload', [[], {}, {'dataset_id': 'another-household'},
    {'dataset_id': 'synthetic-demo', 'version': '../test-v1'},
    {'dataset_id': 'synthetic-demo', 'daily_totals': None}])
def test_dataset_and_request_contract(release_data, payload):
    app = inference_app.create_app(release_data[0], 'test-v1')
    assert wsgi(app, '/api/predict', payload)['status'] == '422 Unprocessable Entity'


def test_release_is_immutable_and_versions_are_explicit(release_data):
    root, daily, bundle, snapshot, manifest = release_data
    before = (root / 'test-v1/manifest.json').read_bytes()
    with pytest.raises(FileExistsError):
        publish(root, 'test-v1', 'synthetic-demo', bundle, daily, snapshot)
    assert (root / 'test-v1/manifest.json').read_bytes() == before
    publish(root, 'test-v2', 'synthetic-demo', bundle, daily, snapshot)
    first = ModelRelease(root, 'test-v1').predict({'dataset_id': 'synthetic-demo'})
    second = ModelRelease(root, 'test-v2').predict({'dataset_id': 'synthetic-demo'})
    assert first['model_version'] == 'test-v1' and second['model_version'] == 'test-v2'
    assert first['forecasts'] == second['forecasts']
    with pytest.raises(ValueError): ModelRelease(root, '../test-v1')


@pytest.mark.parametrize('corruption', ['weights', 'history', 'runtime', 'identity', 'features'])
def test_invalid_release_fails_before_deserialization(release_data, tmp_path, monkeypatch, corruption):
    root, *_ = release_data
    shutil.copytree(root / 'test-v1', tmp_path / 'test-v1')
    folder = tmp_path / 'test-v1'
    if corruption == 'weights': (folder / 'model.joblib').write_bytes(b'broken')
    elif corruption == 'history': (folder / 'history.json').write_text('[]')
    else:
        manifest = json.loads((folder / 'manifest.json').read_text())
        if corruption == 'runtime': manifest['runtime']['sklearn'] = 'wrong-version'
        elif corruption == 'identity': manifest['model_version'] = 'another-version'
        else: manifest['feature_order'].reverse()
        (folder / 'manifest.json').write_text(json.dumps(manifest))
    def forbidden(*args, **kwargs): raise AssertionError('Deserialized an invalid release')
    monkeypatch.setattr(model_store.joblib, 'load', forbidden)
    with pytest.raises(ValueError): ModelRelease(tmp_path, 'test-v1')


def test_request_errors_and_readiness(release_data, monkeypatch, tmp_path):
    app = inference_app.create_app(release_data[0], 'test-v1')
    assert wsgi(app, '/api/predict', raw=b'{bad')['status'].startswith('422')
    assert wsgi(app, '/api/predict', {}, content_type='text/plain')['status'].startswith('415')
    assert wsgi(app, '/api/predict', {}, origin='https://untrusted.example')['status'].startswith('403')
    assert wsgi(app, '/api/predict', raw=b'')['status'].startswith('413')
    assert wsgi(app, '/api/predict', raw=b'x' * (2 * 1024 * 1024 + 1))['status'].startswith('413')
    assert wsgi(app, '/api/ready', method='HEAD')['body'] == b''
    assert wsgi(app, '/models/test-v1/model.joblib')['status'].startswith('404')
    assert wsgi(app, '/api/analyze', {'mode': 'csv'})['status'].startswith('403')
    monkeypatch.setattr(inference_app, '_application', None)
    monkeypatch.setenv('MODEL_DIR', str(tmp_path))
    monkeypatch.setenv('MODEL_VERSION', 'missing')
    assert wsgi(inference_app.application, '/api/ready')['status'].startswith('503')


def test_public_inference_refuses_private_snapshot(release_data, tmp_path):
    _, daily, bundle, snapshot, _ = release_data
    private = deepcopy(snapshot)
    private['meta']['synthetic'] = False
    publish(tmp_path, 'private-v1', 'household', bundle, daily, private)
    with pytest.raises(ValueError, match='fictional'):
        inference_app.create_app(tmp_path, 'private-v1')


def test_prediction_dashboard_assets_and_navigation(release_data):
    app = inference_app.create_app(release_data[0], 'test-v1')
    index = wsgi(app, '/')['body']
    assert b'>Demo dataset</a>' in index
    assert b'Review transactions</a>' not in index
    for route in ['/styles.css', '/app.js', '/forecast-plan.js', '/document-review.js', '/demo-data.js', '/import.html']:
        assert wsgi(app, route)['status'] == '200 OK'
