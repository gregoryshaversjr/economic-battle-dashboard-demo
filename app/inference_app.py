"""Production WSGI entry point: load a release once and serve predictions without fitting."""
import json
import mimetypes
import os
from pathlib import Path
import threading
from urllib.parse import unquote

from src.model_store import ModelRelease
from src.observability import RequestLog

ROOT = Path(__file__).resolve().parents[1]
PUBLIC_FILES = {'index.html', 'styles.css', 'app.js', 'forecast-plan.js', 'demo-data.js', 'document-review.js'}
MAX_BODY = 2 * 1024 * 1024


def create_app(model_dir, version):
    """Load the selected trusted artifact before this worker becomes ready."""
    release = ModelRelease(model_dir, version)
    if release.snapshot.get('meta', {}).get('synthetic') is not True:
        raise ValueError('This public demo serves fictional releases only; private training remains offline')
    snapshot = dict(release.snapshot)
    snapshot['model'] = {key: release.manifest[key] for key in
                         ('model_version', 'dataset_id', 'training_end', 'dataset_sha256')}

    def app(environ, start_response):
        method = environ.get('REQUEST_METHOD', 'GET')
        route = unquote(environ.get('PATH_INFO', '/'))

        def reply(status, value, content_type='application/json; charset=utf-8'):
            raw = value if isinstance(value, bytes) else json.dumps(value, allow_nan=False).encode()
            start_response(status, [('Content-Type', content_type), ('Content-Length', str(len(raw))),
                                    ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff')])
            return [b'' if method == 'HEAD' else raw]

        def payload():
            origin = environ.get('HTTP_ORIGIN')
            if origin and origin != environ.get('wsgi.url_scheme', 'http') + '://' + environ.get('HTTP_HOST', ''):
                raise PermissionError('Origin not allowed')
            if environ.get('CONTENT_TYPE', '').split(';')[0] != 'application/json':
                raise TypeError('Send application/json')
            length = int(environ.get('CONTENT_LENGTH', '0'))
            if not 0 < length <= MAX_BODY:
                raise OverflowError('Request must be nonempty and at most 2 MB')
            return json.loads(environ['wsgi.input'].read(length))

        try:
            if method in {'GET', 'HEAD'}:
                if route in {'/api/health', '/api/ready'}:
                    return reply('200 OK', dict(status='ready', model_version=version,
                        dataset_id=release.manifest['dataset_id'], training_on_requests=False))
                if route == '/api/model':
                    return reply('200 OK', release.manifest)
                if route == '/api/runs/latest':
                    return reply('200 OK', snapshot)
                name = 'index.html' if route == '/' else route.removeprefix('/')
                if name in PUBLIC_FILES:
                    if name == 'demo-data.js':
                        return reply('200 OK', ('window.BATTLE_DEMO = ' + json.dumps(snapshot, allow_nan=False) + ';').encode(), 'application/javascript; charset=utf-8')
                    content = (ROOT / 'ui' / name).read_bytes()
                    if name == 'index.html':
                        content = content.replace(b'<a class="nav-item" href="review.html">Review transactions</a>', b'')
                        content = content.replace(b'>Add transactions</a>', b'>Demo dataset</a>')
                    return reply('200 OK', content,
                                 mimetypes.guess_type(name)[0] or 'application/octet-stream')
                if route in {'/import.html', '/review.html'}:
                    return reply('200 OK', b'<!doctype html><title>Demo dataset</title><h1>Fictional spending demo</h1><p>This demo uses a fixed fictional spending history. Personal document uploads and transaction editing are unavailable in this version.</p><a href="/">Return to dashboard</a>', 'text/html; charset=utf-8')
                return reply('404 Not Found', {'error': 'Not found'})
            if method == 'POST' and route == '/api/predict':
                return reply('200 OK', release.predict(payload()))
            if method == 'POST' and route == '/api/analyze':
                if payload() != {'mode': 'demo'} or snapshot['meta'].get('synthetic') is not True:
                    return reply('403 Forbidden', {'error': 'Training and upload analysis run offline; use /api/predict for this dataset'})
                return reply('200 OK', snapshot)
            return reply('405 Method Not Allowed', {'error': 'Method not allowed'})
        except PermissionError as error:
            return reply('403 Forbidden', {'error': str(error)})
        except TypeError as error:
            return reply('415 Unsupported Media Type', {'error': str(error)})
        except OverflowError as error:
            return reply('413 Payload Too Large', {'error': str(error)})
        except (ValueError, KeyError, UnicodeError):
            return reply('422 Unprocessable Entity', {'error': 'Invalid prediction request; check dataset_id, daily dates and categories'})

    return app


_application = None
_lock = threading.Lock()


def _serve(environ, start_response):
    """Cache one configured release per worker. Missing/bad artifacts fail closed."""
    global _application
    if _application is None:
        with _lock:
            if _application is None:
                try:
                    _application = create_app(os.environ.get('MODEL_DIR', ROOT / 'models'),
                                              os.environ.get('MODEL_VERSION', 'demo-v1'))
                except Exception:
                    raw = b'{"status":"not_ready","error":"Model release unavailable or incompatible"}'
                    start_response('503 Service Unavailable', [('Content-Type', 'application/json'), ('Content-Length', str(len(raw)))])
                    return [raw]
    return _application(environ, start_response)


application = RequestLog(_serve)
