"""Small warm prediction benchmark, following a successful smoke check."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import time
from urllib.parse import urlparse

from smoke_inference import request


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--requests', type=int, default=20)
    parser.add_argument('--concurrency', type=int, default=2)
    args = parser.parse_args()
    if not 1 <= args.requests <= 200 or not 1 <= args.concurrency <= 4:
        parser.error('Use 1–200 requests and concurrency 1–4')
    if urlparse(args.url).scheme not in {'http', 'https'}:
        parser.error('Use an HTTP(S) URL')

    def measure(_):
        started = time.perf_counter()
        try:
            response = request(args.url, '/api/predict', {'dataset_id': 'synthetic-demo'})
            success = response.get('model_version') == args.version
        except Exception:
            success = False
        return (time.perf_counter() - started) * 1000, success

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        outcomes = list(pool.map(measure, range(args.requests)))
    duration = time.perf_counter() - started
    timings = sorted(value for value, success in outcomes if success)
    failures = sum(not success for _, success in outcomes)
    result = dict(context='warm_after_smoke_not_cold_start', requests=args.requests,
        concurrency=args.concurrency, failures=failures, model_version=args.version,
        elapsed_seconds=duration, successful_requests_per_second=len(timings) / duration,
        p50_ms=timings[math.ceil(len(timings) * .50) - 1] if timings else None,
        p95_ms=timings[math.ceil(len(timings) * .95) - 1] if timings else None)
    print(json.dumps(result, indent=2, allow_nan=False))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
