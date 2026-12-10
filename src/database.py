"""Local SQLite persistence. One atomic dataset/result snapshot per successful run."""
import json
import sqlite3
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / 'data' / 'local' / 'battle.db'


def connect(path=DEFAULT_PATH):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=15)
    connection.execute('PRAGMA foreign_keys = ON')
    connection.executescript('''
        CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY,
            created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
            label TEXT NOT NULL,
            synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
            coverage_start TEXT NOT NULL,
            coverage_end TEXT NOT NULL,
            result_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS transactions (
            run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
            row_number INTEGER NOT NULL,
            date TEXT NOT NULL,
            description TEXT NOT NULL,
            amount REAL NOT NULL CHECK(amount >= 0),
            kind TEXT NOT NULL,
            account TEXT NOT NULL,
            category TEXT NOT NULL,
            PRIMARY KEY(run_id, row_number)
        );
        PRAGMA user_version = 1;
    ''')
    return connection


def save_result(result, path=DEFAULT_PATH):
    """Commit results and normalized transactions together, or neither."""
    encoded = json.dumps(result, allow_nan=False)
    connection = connect(path)
    try:
        with connection:
            meta = result['meta']
            cursor = connection.execute(
                'INSERT INTO runs(label,synthetic,coverage_start,coverage_end,result_json) VALUES(?,?,?,?,?)',
                (meta['label'], int(meta['synthetic']), meta['coverage_start'], meta['coverage_end'], encoded))
            run_id = cursor.lastrowid
            connection.executemany(
                'INSERT INTO transactions VALUES(?,?,?,?,?,?,?,?)',
                [(run_id, index, row['date'], row['description'], row['amount'], row['kind'],
                  row['account'], row['category']) for index, row in enumerate(result['transactions'])])
            return run_id
    finally:
        connection.close()


def latest_result(path=DEFAULT_PATH):
    connection = connect(path)
    try:
        row = connection.execute('SELECT id,created_at,result_json FROM runs ORDER BY id DESC LIMIT 1').fetchone()
        if row is None:
            return None
        result = json.loads(row[2])
        result['storage'] = {'run_id': row[0], 'saved_at': row[1]}
        return result
    finally:
        connection.close()
