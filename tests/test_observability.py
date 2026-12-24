"""Request logs remain useful without storing request payloads or arbitrary paths."""
from io import BytesIO
import json
import logging

import pytest

from src.observability import RequestLog


class Events:
    def __init__(self):
        self.values = []

    def info(self, value):
        self.values.append(json.loads(value))


def test_request_identity_status_latency_and_no_financial_input(monkeypatch):
    events = Events()
    headers = {}
    monkeypatch.setenv('MODEL_VERSION', 'gcp-example')
    monkeypatch.setenv('K_REVISION', 'forecasting-00001')

    def app(env, respond):
        respond('422 Unprocessable Entity', [('Content-Type', 'application/json')])
        return [b'{"error":"invalid"}']

    env = dict(PATH_INFO='/private-customer-123', QUERY_STRING='token=secret-query',
        REQUEST_METHOD='POST', REMOTE_ADDR='192.0.2.1', HTTP_AUTHORIZATION='Bearer secret-token',
        **{'wsgi.input': BytesIO(b'{"account":"secret-account"}')})
    body = b''.join(RequestLog(app, events)(env, lambda status, values: headers.update(values)))
    assert body == b'{"error":"invalid"}'
    event = events.values[0]
    assert event['request_id'] == headers['X-Request-ID']
    assert event['httpRequest']['status'] == 422
    assert float(event['httpRequest']['latency'][:-1]) >= 0
    assert event['httpRequest']['responseSize'] == len(body)
    assert event['route'] == '/unmatched'
    assert event['cloud_revision'] == 'forecasting-00001'
    assert event['model_version'] == 'gcp-example'
    assert event['severity'] == 'WARNING'
    serialized = json.dumps(event)
    for private in ['secret', 'private-customer', '192.0.2.1']:
        assert private not in serialized


def test_streaming_failure_is_logged_and_iterator_closed():
    events = Events()
    closed = []

    def app(env, respond):
        respond('200 OK', [])
        try:
            yield b'partial'
            raise RuntimeError('secret error detail')
        finally:
            closed.append(True)

    with pytest.raises(RuntimeError):
        list(RequestLog(app, events)({'PATH_INFO': '/api/predict'}, lambda *args: None))
    assert closed == [True]
    assert events.values[0]['httpRequest']['status'] == 500
    assert events.values[0]['error_type'] == 'RuntimeError'
    assert 'secret error detail' not in json.dumps(events.values)


def test_model_startup_failure_is_observable(tmp_path, monkeypatch):
    import inference_app
    monkeypatch.setattr(inference_app, '_application', None)
    monkeypatch.setenv('MODEL_DIR', str(tmp_path))
    monkeypatch.setenv('MODEL_VERSION', 'missing')
    events = Events()
    body = b''.join(RequestLog(inference_app._serve, events)(
        {'PATH_INFO': '/api/ready'}, lambda *args: None))
    assert json.loads(body)['status'] == 'not_ready'
    assert events.values[0]['httpRequest']['status'] == 503
