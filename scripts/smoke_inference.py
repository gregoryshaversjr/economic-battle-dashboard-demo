"""HTTP checks used against both Gunicorn and the final Docker runtime."""
import argparse
import json
import time
import urllib.error
import urllib.request


def request(url, path, payload=None, origin=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Content-Type': 'application/json'}
    if origin:
        headers['Origin'] = origin
    req = urllib.request.Request(url + path, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.load(response)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--revision', help='Expected training source revision')
    args = parser.parse_args()
    for attempt in range(30):
        try:
            ready = request(args.url, '/api/ready')
            break
        except (OSError, urllib.error.URLError):
            if attempt == 29:
                raise
            time.sleep(1)
    assert ready['model_version'] == args.version
    assert ready['training_on_requests'] is False
    first = request(args.url, '/api/predict', {'dataset_id': 'synthetic-demo'})
    second = request(args.url, '/api/predict', {'dataset_id': 'synthetic-demo'})
    assert first == second
    # Exercise the browser's same-origin POST through the hosting proxy.
    from urllib.parse import urlsplit
    parts = urlsplit(args.url)
    origin = parts.scheme + '://' + parts.netloc
    assert request(args.url, '/api/predict', {'dataset_id': 'synthetic-demo'}, origin=origin) == first
    assert first['model_version'] == args.version
    assert first['forecast_start'] == '2026-10-01'
    assert any(row['category'] == 'Household total' for row in first['forecasts'])
    manifest = request(args.url, '/api/model')
    assert manifest['model_version'] == args.version
    if args.revision:
        assert manifest['code_revision'] == args.revision
    assert request(args.url, '/api/runs/latest')['model']['model_version'] == args.version
    try:
        request(args.url, '/api/predict', {'dataset_id': 'different-household'})
    except urllib.error.HTTPError as error:
        assert error.code == 422
    else:
        raise AssertionError('Cross-dataset inference was accepted')
    print(f'Prediction service passed smoke checks for {args.version}')


if __name__ == '__main__':
    main()
