"""Local analytics API. Keep VS Code Live Server for the HTML/CSS/JS frontend."""
import json
import logging
import mimetypes
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from src.service import analyze
from src.database import DEFAULT_PATH, save_result, latest_result

ROOT = Path(__file__).resolve().parents[1]

ALLOWED_ORIGINS = {'http://127.0.0.1:5500', 'http://localhost:5500', 'http://127.0.0.1:8765', 'http://localhost:8765'}
MAX_BODY = 2 * 1024 * 1024
BUSY = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass  # Do not log imported financial information.

    def allowed(self):
        origin = self.headers.get('Origin')
        return origin is None or origin in ALLOWED_ORIGINS

    def reply(self, status, body=None):
        raw = b'' if body is None else json.dumps(body, allow_nan=False).encode()
        self.send_response(status)
        origin = self.headers.get('Origin')
        if origin in ALLOWED_ORIGINS:
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        if raw:
            self.wfile.write(raw)

    def do_OPTIONS(self):
        if not self.allowed():
            return self.reply(403, {'error': 'Origin not allowed'})
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', self.headers.get('Origin', 'http://127.0.0.1:5500'))
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {'error': 'Origin not allowed'})
        if urlsplit(self.path).path == '/api/review':
            from src.local_review import listing
            try:return self.reply(200,listing())
            except ValueError as error:return self.reply(422,{'error':str(error)})
        if urlsplit(self.path).path == '/api/runs/latest':
            try:
                result = latest_result(self.server.database_path)
                return self.reply(200, result) if result else self.reply(404, {'error': 'No saved analysis yet. Run an analysis first.'})
            except Exception:
                logging.exception('Database read failed')
                return self.reply(500, {'error': 'Could not read the local database.'})
        route=urlsplit(self.path).path
        if route != '/api/health':
            name='index.html' if route=='/' else route.removeprefix('/')
            if name not in {'index.html','review.html','review.js','import.html','styles.css','app.js', 'forecast-plan.js','demo-data.js','demo-transactions.csv'}:
                return self.reply(404, {'error': 'Not found'})
            raw=(ROOT/'ui'/name).read_bytes()
            self.send_response(200)
            self.send_header('Content-Type',(mimetypes.guess_type(name)[0] or 'application/octet-stream')+'; charset=utf-8')
            self.send_header('Content-Length',str(len(raw)))
            self.send_header('Cache-Control','no-store')
            self.send_header('X-Content-Type-Options','nosniff')
            self.end_headers()
            self.wfile.write(raw)
            return
        self.reply(200, {'status': 'ready', 'schema_version': 1})

    def do_POST(self):
        if not self.allowed():
            return self.reply(403, {'error': 'Origin not allowed'})
        if urlsplit(self.path).path not in {'/api/analyze','/api/review'}:
            return self.reply(404, {'error': 'Not found'})
        if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
            return self.reply(415, {'error': 'Send application/json'})
        try:
            size = int(self.headers.get('Content-Length', '0'))
        except ValueError:
            return self.reply(400, {'error': 'Invalid body length'})
        if not 0 < size <= MAX_BODY:
            return self.reply(413, {'error': 'Request must be nonempty and at most 2 MB'})
        if not BUSY.acquire(blocking=False):
            return self.reply(409, {'error': 'An analysis is already running; try again shortly'})
        try:
            self.connection.settimeout(15)
            payload = json.loads(self.rfile.read(size))
            if urlsplit(self.path).path == '/api/review':
                from src.local_review import save
                return self.reply(200,save(payload,self.server.database_path))
            result = analyze(payload)
            run_id = save_result(result, self.server.database_path)
            result['storage'] = {'run_id': run_id}
            self.reply(200, result)
        except (ValueError, UnicodeError):
            # Validation errors contain contract messages, not transaction rows.
            import sys
            exc = sys.exception()
            message = 'Invalid JSON request' if isinstance(exc, json.JSONDecodeError) else str(exc)
            self.reply(422, {'error': message})
        except Exception:
            logging.exception('Analysis failed')
            self.reply(500, {'error': 'Analysis failed. Review the local API console.'})
        finally:
            BUSY.release()


def make_server(port=8765, database_path=DEFAULT_PATH):
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.database_path = database_path
    return server


if __name__ == '__main__':
    print('Python analytics API: http://127.0.0.1:8765 (leave this terminal open)', flush=True)
    make_server().serve_forever()
