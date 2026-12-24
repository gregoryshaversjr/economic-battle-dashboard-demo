"""Small WSGI request logger: status and timing, without financial inputs or URLs."""
import json
import logging
import os
import sys
import time
import uuid


ROUTES = frozenset({'/', '/api/health', '/api/ready', '/api/model', '/api/predict',
                    '/api/analyze', '/api/runs/latest', '/styles.css', '/app.js',
                    '/forecast-plan.js', '/document-review.js', '/demo-data.js',
                    '/import.html', '/review.html'})


def request_logger():
    logger = logging.getLogger('forecasting.requests')
    if not logger.handlers:
        logger.addHandler(logging.StreamHandler(sys.stdout))
    logger.setLevel(logging.INFO)
    logger.propagate = False
    return logger


class RequestLog:
    """Log streaming completion and failures, including model-startup failures."""

    def __init__(self, app, logger=None):
        self.app = app
        self.logger = logger if logger is not None else request_logger()

    def __call__(self, environ, start_response):
        started = time.perf_counter()
        request_id = uuid.uuid4().hex
        route = environ.get('PATH_INFO', '/')
        route = route if route in ROUTES else '/unmatched'
        method = environ.get('REQUEST_METHOD', 'GET')
        method = method if method in {'GET', 'HEAD', 'POST', 'PUT', 'DELETE', 'OPTIONS', 'PATCH'} else 'OTHER'
        status = 500
        size = 0
        error_type = None
        response = None

        def capture_status(value, headers, exc_info=None):
            nonlocal status
            status = int(value.split()[0])
            headers = [*headers, ('X-Request-ID', request_id)]
            return start_response(value, headers, exc_info) if exc_info else start_response(value, headers)

        try:
            response = self.app(environ, capture_status)
            for chunk in response:
                size += len(chunk)
                yield chunk
        except Exception as error:
            status = 500
            error_type = type(error).__name__
            raise
        finally:
            try:
                if response is not None and hasattr(response, 'close'):
                    response.close()
            finally:
                event = dict(event='http_request', request_id=request_id, route=route,
                    model_version=os.environ.get('MODEL_VERSION', 'demo-v1'),
                    code_revision=os.environ.get('CODE_REVISION', 'local'),
                    cloud_revision=os.environ.get('K_REVISION', 'local'),
                    severity='ERROR' if status >= 500 else ('WARNING' if status >= 400 else 'INFO'),
                    httpRequest=dict(requestMethod=method, status=status,
                        latency=f'{time.perf_counter() - started:.6f}s', responseSize=size))
                if error_type:
                    event['error_type'] = error_type
                self.logger.info(json.dumps(event, allow_nan=False))
