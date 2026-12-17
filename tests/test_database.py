import sqlite3
import pytest
from src.database import save_result, latest_result


def snapshot(amount=10):
    return {'schema_version': 1, 'meta': {'label': 'Synthetic test', 'synthetic': True,
            'coverage_start': '2026-01-01', 'coverage_end': '2026-04-30'},
            'transactions': [{'date': '2026-01-01', 'description': "Grocery ' test",
            'amount': amount, 'kind': 'purchase', 'account': 'DEMO', 'category': 'Groceries'}],
            'metrics': [], 'errors': [], 'audit': [], 'forecasts': []}


def test_persistence_and_latest(tmp_path):
    path = tmp_path / 'local' / 'test.db'
    assert latest_result(path) is None
    first = snapshot()
    assert save_result(first, path) == 1
    second = snapshot(20)
    assert save_result(second, path) == 2
    loaded = latest_result(path)
    assert loaded['transactions'] == second['transactions']
    assert loaded['meta']['synthetic'] is True
    assert loaded['storage']['run_id'] == 2
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0] == 2
        assert db.execute('SELECT sum(amount) FROM transactions').fetchone()[0] == 30
        assert db.execute('PRAGMA user_version').fetchone()[0] == 1


def test_atomic_failure_preserves_previous(tmp_path):
    path = tmp_path / 'test.db'
    save_result(snapshot(), path)
    with pytest.raises(sqlite3.IntegrityError):
        save_result(snapshot(-1), path)
    assert latest_result(path)['storage']['run_id'] == 1
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM transactions').fetchone()[0] == 1
