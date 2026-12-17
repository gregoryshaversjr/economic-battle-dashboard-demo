from io import BytesIO
import json
import sqlite3
import pytest
from hosted_app import create_app
from src.database import save_result


@pytest.fixture(scope='module')
def hosted(tmp_path_factory):
    path = tmp_path_factory.mktemp('hosted') / 'demo.db'
    return create_app(path), path


def call(app, route, method='GET', payload=None):
    raw = json.dumps(payload).encode() if payload is not None else b''
    response = {}
    env = {'PATH_INFO': route, 'REQUEST_METHOD': method, 'CONTENT_LENGTH': str(len(raw)), 'wsgi.input': BytesIO(raw)}
    def start(status, headers):
        response.update(status=status, headers=dict(headers))
    response['body'] = b''.join(app(env, start))
    return response


def test_public_pages_and_file_boundary(hosted):
    app, _ = hosted
    assert call(app, '/')['status'] == '200 OK'
    page = call(app, '/import.html')['body']
    assert b'analysis-form' not in page and b'Upload budget or statement PDFs' in page
    assert b'id="transaction-file"' not in page and b'id="analyze-csv"' not in page
    assert b'id="coverage-reviewed"' not in page
    for path in ['/../hosted_app.py', '/data/battle.db', '/music.js', '/src/service.py']:
        assert call(app, path)['status'] == '404 Not Found'
    assert call(app, '/styles.css')['headers']['X-Content-Type-Options'] == 'nosniff'


def test_public_no_import_or_database_growth(hosted):
    app, path = hosted
    assert call(app, '/api/analyze', 'POST', {'mode': 'csv', 'csv': 'private'})['status'] == '403 Forbidden'
    for _ in range(2):
        response = call(app, '/api/analyze', 'POST', {'mode': 'demo'})
        assert json.loads(response['body'])['meta']['synthetic'] is True
    assert json.loads(call(app, '/api/runs/latest')['body'])['meta']['source'] == 'demo'
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0] == 1
    # A fresh app instance restores the same persisted synthetic result.
    assert call(create_app(path), '/api/runs/latest')['body'] == call(app, '/api/runs/latest')['body']


def test_public_refuses_user_data_database(tmp_path):
    path = tmp_path / 'private.db'
    save_result({'meta': {'label':'User', 'synthetic':False, 'source':'csv', 'coverage_start':'2026-01-01', 'coverage_end':'2026-05-01'}, 'transactions':[]}, path)
    with pytest.raises(RuntimeError, match='synthetic demo'):
        create_app(path)
