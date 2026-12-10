"""Synthetic-only public WSGI demo. Local import API remains in server.py."""
import json
import mimetypes
import os
import threading
from pathlib import Path
from urllib.parse import unquote
from src.database import latest_result, save_result
from src.service import analyze

UI = Path(__file__).parent / 'ui'
PUBLIC_FILES = {'index.html', 'import.html', 'styles.css', 'app.js', 'demo-data.js', 'demo-transactions.csv'}


def create_app(database_path=None):
    path = Path(database_path or os.environ.get('DEMO_DATABASE_PATH', 'data/public-demo/battle.db'))
    result = latest_result(path)
    if result is None:
        save_result(analyze({'mode': 'demo'}), path)
        result = latest_result(path)
    # Public database is separate; refuse to serve even a mistaken user-data snapshot.
    if result['meta'].get('synthetic') is not True or result['meta'].get('source') != 'demo':
        raise RuntimeError('Public hosting requires a synthetic demo database')

    def app(environ, start_response):
        def reply(status, content, content_type='application/json; charset=utf-8'):
            raw = json.dumps(content, allow_nan=False).encode() if isinstance(content, dict) else content
            start_response(status, [('Content-Type', content_type), ('Content-Length', str(len(raw))),
                ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
                ('Referrer-Policy', 'same-origin'), ('X-Frame-Options', 'DENY')])
            return [raw] if environ.get('REQUEST_METHOD') != 'HEAD' else []
        method = environ.get('REQUEST_METHOD', 'GET')
        route = unquote(environ.get('PATH_INFO', '/'))
        if route == '/api/analyze' and method == 'POST':
            try:
                length = int(environ.get('CONTENT_LENGTH', '0'))
                if not 0 < length <= 1024:
                    return reply('413 Payload Too Large', {'error': 'Public demo accepts only a small demo request'})
                payload = json.loads(environ['wsgi.input'].read(length))
            except (ValueError, UnicodeError):
                return reply('422 Unprocessable Entity', {'error': 'Invalid JSON'})
            if payload != {'mode': 'demo'}:
                return reply('403 Forbidden', {'error': 'Uploads are disabled on the public synthetic demo'})
            # Reuse the reproducible saved demo; public requests do not refit or append runs.
            return reply('200 OK', result)
        if method not in {'GET', 'HEAD'}:
            return reply('405 Method Not Allowed', {'error': 'Method not allowed'})
        if route == '/api/health':
            return reply('200 OK', {'status': 'ready', 'schema_version': 1, 'public_demo': True})
        if route == '/api/runs/latest':
            return reply('200 OK', result)
        name = 'index.html' if route == '/' else route.removeprefix('/')
        if name not in PUBLIC_FILES:
            return reply('404 Not Found', {'error': 'Not found'})
        content = (UI / name).read_bytes()
        if name == 'import.html':
            import re
            text = content.decode()
            text = re.sub(r'<details id="csv-import".*?</details>',
                '<p class="notice">Public synthetic demo. Uploads and transaction editing are disabled. Use the local application for reviewed imports.</p>', text, flags=re.S)
            text = text.replace('Bring in reviewed transactions, then run your analysis.', 'Explore the saved synthetic dataset. No personal financial data is accepted.')
            content = text.encode()
        return reply('200 OK', content, (mimetypes.guess_type(name)[0] or 'application/octet-stream') + '; charset=utf-8')
    return app


def application(environ, start_response):
    # Initialized once by the process, including seeded synthetic SQLite storage.
    global _application
    if _application is None:
        with _initialization_lock:
            if _application is None:
                _application = create_app()
    return _application(environ, start_response)


_application = None
_initialization_lock = threading.Lock()
