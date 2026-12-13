"""Synthetic-only public WSGI demo. Local import API remains in server.py."""
import json
import base64
import binascii
import hashlib
import hmac
import time
import mimetypes
import os
import threading
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote
from src.database import latest_result, save_result
from src.service import analyze

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'ui'
PDF_FORM = '<section class="panel"><h2>Upload budget or statement PDFs</h2><p>Personal budgets: upload one text-based monthly budget with a Budget heading and labeled amounts (for example Income: $4,000.00 and Rent: $1,200.00). Choose its month below and review the extracted lines. Monthly plans support budget-based forecasting, breakdowns, searchable plan entries and scenario adjustments. For trained forecasts and model comparisons, upload actual dated spending history covering 113-730 days. Other-bank PDFs do not need a special format: review and correct the extracted records before analysis. Do not turn a monthly plan into invented past transactions. Bank statements: Bank of America checking and Capital One still require 113-730 days. Other-bank statements and scans use OCR when needed and open an editable review step. Check dates, amounts, types, categories and coverage before running the models. Password-protected PDFs must be unlocked first.</p><form id="pdf-form"><label>Budget month (personal budgets only)<input id="budget-month" type="month"></label><label>Budget or statement PDFs<input id="pdf-files" type="file" accept="application/pdf,.pdf" multiple required></label><p>Up to 12 PDFs, 60 pages and 4 MB combined. PDFs are sent to this server for temporary processing, then deleted. Results are kept only in this browser tab\'s session, separate from the shared demo. Categories are provisional; review the results. No account balance is predicted.</p><label><input id="pdf-confirm" type="checkbox" required> I consent to temporary PDF processing and confirm these are monthly budget figures or complete statement coverage for these dates.</label><button class="action" id="analyze-pdf" type="submit">Analyze PDFs</button><button class="action" id="clear-pdf" type="button">Clear uploaded results</button></form><p><a href="index.html#forecast">View budget or forecasts</a> or <a href="index.html#transactions">view details</a> after analysis.</p></section>'

PUBLIC_FILES = {'index.html', 'import.html', 'styles.css', 'app.js', 'forecast-plan.js', 'demo-data.js', 'demo-transactions.csv', 'document-review.js'}



def password_protected(application):
    """Protect every content/data route; only a data-free health probe is public."""
    failures = []
    lock = threading.Lock()

    def guarded(environ, start_response):
        route = unquote(environ.get('PATH_INFO', '/'))
        method = environ.get('REQUEST_METHOD', 'GET')
        def deny(status, text, challenge=False):
            body = text.encode('utf-8')
            headers = [('Content-Type', 'text/plain; charset=utf-8'),
                       ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'),
                       ('X-Content-Type-Options', 'nosniff'), ('X-Robots-Tag', 'noindex, nofollow'),
                       ('Strict-Transport-Security', 'max-age=31536000')]
            if challenge:
                headers.append(('WWW-Authenticate', 'Basic realm="Household Dashboard", charset="UTF-8"'))
            if status.startswith('429'):
                headers.append(('Retry-After', '60'))
            start_response(status, headers)
            return [b'' if method == 'HEAD' else body]
        # Render may check readiness without knowing the shared credential.
        # This endpoint never serves transactions, configuration, or other app content.
        if route == '/api/health' and method in {'GET', 'HEAD'}:
            return deny('200 OK', 'ready')
        password = os.environ.get('DASHBOARD_PASSWORD', '')
        if len(password) < 16:
            return deny('503 Service Unavailable', 'Dashboard locked. The owner needs to configure access.')
        if environ.get('wsgi.url_scheme') != 'https':
            return deny('403 Forbidden', 'Use the HTTPS website to sign in.')
        now = time.monotonic()
        with lock:
            failures[:] = [stamp for stamp in failures if now-stamp < 60]
            if len(failures) >= 10:
                return deny('429 Too Many Requests', 'Too many sign-in attempts. Wait one minute and retry.')
        header = environ.get('HTTP_AUTHORIZATION', '')
        username = supplied = ''
        try:
            scheme, value = header.split(' ', 1)
            if scheme.lower() != 'basic' or len(value) > 4096:
                raise ValueError()
            username, supplied = base64.b64decode(value, validate=True).decode('utf-8').split(':', 1)
        except (ValueError, UnicodeError, binascii.Error):
            pass
        valid = hmac.compare_digest(hashlib.sha256(supplied.encode()).digest(),
                                    hashlib.sha256(password.encode()).digest())
        valid = valid and hmac.compare_digest(username.encode(), b'household')
        if not valid:
            if header:
                with lock:
                    failures.append(now)
            return deny('401 Unauthorized', 'Sign in to view this household dashboard.', True)
        def private_response(status, headers, exc_info=None):
            headers = [(k,v) for k,v in headers if k.lower() not in {'cache-control','x-robots-tag'}]
            headers += [('Cache-Control','no-store'), ('X-Robots-Tag','noindex, nofollow'),
                        ('Strict-Transport-Security','max-age=31536000')]
            return start_response(status, headers, exc_info)
        return application(environ, private_response)
    return guarded


def create_app(database_path=None):
    path = Path(database_path or os.environ.get('DEMO_DATABASE_PATH', ROOT / 'data/public-demo/battle.db'))
    result = latest_result(path)
    if result is None:
        save_result(analyze({'mode': 'demo'}), path)
        result = latest_result(path)
    # Public database is separate; refuse to serve even a mistaken user-data snapshot.
    if result['meta'].get('synthetic') is not True or result['meta'].get('source') != 'demo':
        raise RuntimeError('Public hosting requires a synthetic demo database')

    upload_lock = threading.BoundedSemaphore(1)

    def app(environ, start_response):
        def reply(status, content, content_type='application/json; charset=utf-8'):
            raw = json.dumps(content, allow_nan=False).encode() if isinstance(content, dict) else content
            start_response(status, [('Content-Type', content_type), ('Content-Length', str(len(raw))),
                ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'),
                ('Referrer-Policy', 'same-origin'), ('X-Frame-Options', 'DENY')])
            return [raw] if environ.get('REQUEST_METHOD') != 'HEAD' else []
        method = environ.get('REQUEST_METHOD', 'GET')
        route = unquote(environ.get('PATH_INFO', '/'))
        if route == '/api/pdf' and method == 'POST':
            origin = environ.get('HTTP_ORIGIN')
            if origin and origin != environ.get('wsgi.url_scheme', 'https') + '://' + environ.get('HTTP_HOST', ''):
                return reply('403 Forbidden', {'error': 'Upload from this website only.'})
            if environ.get('CONTENT_TYPE', '').split(';')[0] != 'application/json':
                return reply('415 Unsupported Media Type', {'error': 'Send a PDF upload request.'})
            try:
                length = int(environ.get('CONTENT_LENGTH', '0'))
            except ValueError:
                length = 0
            if not 0 < length <= 5_600_000:
                return reply('413 Payload Too Large', {'error': 'Choose PDFs totaling no more than 4 MB.'})
            if not upload_lock.acquire(blocking=False):
                return reply('503 Service Unavailable', {'error': 'PDF analysis is busy. Please retry shortly.'})
            try:
                raw = environ['wsgi.input'].read(length)
                worker = subprocess.run([sys.executable, '-m', 'src.pdf_upload'], input=raw,
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=ROOT / 'app', timeout=105, env={**os.environ,'OMP_THREAD_LIMIT':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
                answer = json.loads(worker.stdout)
                if 'error' in answer:
                    return reply('422 Unprocessable Entity', {'error': answer['error']})
                return reply('200 OK', answer['result'])
            except subprocess.TimeoutExpired:
                return reply('422 Unprocessable Entity', {'error': 'PDF analysis timed out. Try fewer or smaller statements.'})
            except Exception:
                return reply('422 Unprocessable Entity', {'error': 'Invalid PDF request or analysis could not finish.'})
            finally:
                upload_lock.release()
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
        if name.endswith('.html'):
            content=content.replace(b'<a class="nav-item" href="review.html">Review transactions</a>',b'')
        if name == 'import.html':
            import re
            text = content.decode()
            text, removed = re.subn(r'<details id="csv-import".*?<!-- end-csv-import -->',
                PDF_FORM, text, count=1, flags=re.S)
            if removed != 1:
                raise RuntimeError('Public import controls could not be safely removed')
            text = text.replace('Add checked transactions to see your spending and forecasts.', 'Try fictional demo or upload a personal budget or supported statements for temporary analysis.')
            # document-review.js is included by the page template.
            content = text.encode()
        return reply('200 OK', content, (mimetypes.guess_type(name)[0] or 'application/octet-stream') + '; charset=utf-8')
    return app


def _unprotected_application(environ, start_response):
    # Initialized once by the process, including seeded synthetic SQLite storage.
    global _application
    if _application is None:
        with _initialization_lock:
            if _application is None:
                _application = create_app()
    return _application(environ, start_response)


_application = None
_initialization_lock = threading.Lock()

# Environment configuration is checked on every request; missing credentials fail closed.
application = password_protected(_unprotected_application)
