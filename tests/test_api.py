"""HTTP boundaries and the actual analysis endpoint on an ephemeral loopback port."""
import json
import threading
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import pytest
from server import make_server


@pytest.fixture(scope='module')
def api(tmp_path_factory):
    server = make_server(0, tmp_path_factory.mktemp('api') / 'test.db')
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f'http://127.0.0.1:{server.server_port}'
    server.shutdown()
    server.server_close()
    thread.join()


def request(api, path, body=None, origin='http://127.0.0.1:5500', method=None):
    headers = {'Origin':origin, 'Content-Type':'application/json'}
    req = Request(api+path, data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=30) as response:
            return response.status, response.headers, response.read()
    except HTTPError as error:
        return error.code, error.headers, error.read()


def test_health_and_cors(api):
    status, headers, body = request(api, '/api/health')
    assert status == 200
    assert json.loads(body)['status'] == 'ready'
    assert headers['Access-Control-Allow-Origin'] == 'http://127.0.0.1:5500'
    assert headers['Cache-Control'] == 'no-store'
    assert request(api, '/api/health', origin='https://untrusted.example')[0] == 403
    assert request(api, '/api/analyze', method='OPTIONS')[0] == 204


def test_http_demo_and_errors(api):
    status, _, body = request(api, '/api/analyze', b'{"mode":"demo"}')
    assert status == 200
    assert json.loads(body)['meta']['transaction_count'] == 348
    saved = json.loads(request(api, '/api/runs/latest')[2])
    assert saved['transactions'] == json.loads(body)['transactions']
    assert saved['storage']['run_id'] == json.loads(body)['storage']['run_id']
    assert request(api, '/api/runs/latest', origin='https://untrusted.example')[0] == 403
    assert request(api, '/api/analyze', b'not json')[0] == 422
    assert request(api, '/api/analyze', b'{"mode":"csv"}')[0] == 422
    assert request(api, '/api/analyze', b'{"mode":"demo"}', origin='https://untrusted.example')[0] == 403
    assert request(api, '/not-found')[0] == 404


@pytest.mark.parametrize('path, expected', [
    ('/', b'Economic Battle'),
    ('/import.html', b'analysis-form'),
    ('/review.html', b'review.js'),
    ('/app.js', b'BATTLE_DEMO'),
])
def test_local_frontend_assets_resolve_after_code_move(api, path, expected):
    status, _, body = request(api, path)
    assert status == 200
    assert expected in body
