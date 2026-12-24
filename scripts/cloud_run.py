"""Deploy a digest-pinned fictional model, verify it, and restore traffic on failure.

By default prints a plan without contacting Google Cloud. Mutations require --execute.
Project/billing/IAM provisioning is a separate one-time setup described in the runbook.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlparse


ROOT = Path(__file__).resolve().parents[1]
CONFIG = json.loads((ROOT / 'deploy/cloud-run.json').read_text())


def validate(project, account, image=None, revision=None):
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]', project):
        raise ValueError('Use an explicit Google Cloud project ID')
    if not re.fullmatch(r'[a-z][a-z0-9-]{4,28}[a-z0-9]@' + re.escape(project) + r'\.iam\.gserviceaccount\.com', account):
        raise ValueError('Runtime service account must belong to the selected project')
    if revision is not None and not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Source revision must be a complete Git commit SHA')
    if image is not None:
        prefix = f"{CONFIG['region']}-docker.pkg.dev/{project}/{CONFIG['repository']}/{CONFIG['service']}@sha256:"
        if not image.startswith(prefix) or not re.fullmatch(r'[0-9a-f]{64}', image[len(prefix):]):
            raise ValueError('Use a SHA-256 image digest in the configured regional repository')


def base(project):
    return ['--project', project, '--region', CONFIG['region'], '--quiet']


def command(project, account, image, revision, existing):
    validate(project, account, image, revision)
    env = {'MODEL_VERSION': 'gcp-' + revision[:12], 'MODEL_DIR': '/opt/models',
           'CODE_REVISION': revision, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}
    cmd = ['gcloud', 'run', 'deploy', CONFIG['service'], *base(project), '--image', image,
        '--service-account', account, '--cpu', CONFIG['cpu'], '--memory', CONFIG['memory'],
        '--port', str(CONFIG['port']), '--concurrency', str(CONFIG['concurrency']),
        '--timeout', str(CONFIG['timeout_seconds']), '--min', str(CONFIG['min_instances']),
        '--max', str(CONFIG['max_instances']), '--min-instances', '0', '--max-instances', '1',
        '--cpu-throttling', '--no-cpu-boost', '--no-invoker-iam-check', '--tag', 'candidate',
        '--set-env-vars', ','.join(f'{key}={value}' for key, value in env.items()),
        '--startup-probe', 'httpGet.path=/api/ready,httpGet.port=8080,periodSeconds=10,timeoutSeconds=5,failureThreshold=12',
        '--liveness-probe', 'httpGet.path=/api/health,httpGet.port=8080,periodSeconds=30,timeoutSeconds=5,failureThreshold=3',
        '--labels', 'application=forecasting,data=fictional', '--format=json']
    if existing:
        cmd.append('--no-traffic')
    return cmd


def run(cmd):
    result = subprocess.run(cmd, check=True, text=True, capture_output=True)
    return json.loads(result.stdout) if result.stdout.strip() else {}


def describe(project, runner):
    return runner(['gcloud', 'run', 'services', 'describe', CONFIG['service'], *base(project), '--format=json'])


def traffic(service):
    values = {}
    for item in service.get('status', {}).get('traffic', []):
        percent = item.get('percent', 0)
        if percent:
            name = item.get('revisionName')
            if not name or name == 'LATEST':
                raise ValueError('Current traffic must identify concrete revisions')
            values[name] = values.get(name, 0) + percent
    if values and sum(values.values()) != 100:
        raise ValueError('Current traffic is not a complete 100 percent allocation')
    return values


def tagged_url(service, tag):
    for item in service['status']['traffic']:
        if item.get('tag') == tag:
            url = item['url']
            if urlparse(url).scheme != 'https' or not urlparse(url).hostname.endswith('.run.app'):
                raise ValueError('Expected a Google Cloud Run HTTPS URL')
            return url
    raise ValueError('Candidate URL was not returned by Cloud Run')


def set_traffic(project, allocation, runner):
    return runner(['gcloud', 'run', 'services', 'update-traffic', CONFIG['service'], *base(project),
                   '--to-revisions', ','.join(f'{key}={value}' for key, value in allocation.items()), '--format=json'])


def smoke(url, version, revision):
    subprocess.run([sys.executable, str(ROOT / 'scripts/smoke_inference.py'),
        '--url', url, '--version', version, '--revision', revision], check=True,
        stdout=sys.stderr)


def save(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + '\n')


def deploy(project, account, image, revision, output, runner=run, checker=smoke):
    validate(project, account, image, revision)
    services = runner(['gcloud', 'run', 'services', 'list', *base(project),
                      '--filter', f"metadata.name={CONFIG['service']}", '--format=json'])
    before = describe(project, runner) if services else {}
    previous = traffic(before)
    record = dict(operation='deploy', project=project, settings=CONFIG, image=image,
                  source_revision=revision, previous_traffic=previous, status='prepared')
    save(output, record)
    promoted = False
    try:
        runner(command(project, account, image, revision, bool(services)))
        candidate = describe(project, runner)
        target = candidate['status']['latestReadyRevisionName']
        record.update(candidate_revision=target, candidate_url=tagged_url(candidate, 'candidate'))
        checker(record['candidate_url'], 'gcp-' + revision[:12], revision)
        # Mark the attempt before the API call: it may change traffic and then fail.
        promoted = True
        set_traffic(project, {target: 100}, runner)
        live = describe(project, runner)
        checker(live['status']['url'], 'gcp-' + revision[:12], revision)
        if traffic(live) != {target: 100}:
            raise ValueError('Traffic does not point entirely at the verified revision')
        record.update(status='verified', url=live['status']['url'])
    except Exception:
        record['status'] = 'failed'
        if promoted and previous:
            try:
                set_traffic(project, previous, runner)
                if traffic(describe(project, runner)) != previous:
                    raise ValueError('Traffic restoration could not be confirmed')
                record['status'] = 'failed_previous_traffic_restored'
            except Exception:
                record['status'] = 'failed_recovery_required'
                raise
        raise
    finally:
        save(output, record)
    return record


def rollback(project, target, output, runner=run, checker=smoke):
    if not re.fullmatch(re.escape(CONFIG['service']) + r'-[a-z0-9-]+', target):
        raise ValueError('Rollback revision must belong to the configured service')
    before = describe(project, runner)
    previous = traffic(before)
    revision = runner(['gcloud', 'run', 'revisions', 'describe', target, *base(project), '--format=json'])
    if revision['metadata'].get('labels', {}).get('serving.knative.dev/service') != CONFIG['service']:
        raise ValueError('Rollback revision belongs to another service')
    container = revision['spec']['containers'][0]
    env = {item['name']: item.get('value') for item in container.get('env', [])}
    version, code = env.get('MODEL_VERSION'), env.get('CODE_REVISION')
    if not code or not re.fullmatch(r'[0-9a-f]{40}', code) or version != 'gcp-' + code[:12]:
        raise ValueError('Rollback revision has no verifiable model/code identity')
    record = dict(operation='rollback', project=project, target_revision=target,
                  model_version=version, source_revision=code, previous_traffic=previous, status='prepared')
    save(output, record)
    promoted = False
    try:
        runner(['gcloud', 'run', 'services', 'update-traffic', CONFIG['service'], *base(project),
                '--update-tags', 'rollback-check=' + target, '--format=json'])
        checker(tagged_url(describe(project, runner), 'rollback-check'), version, code)
        promoted = True
        set_traffic(project, {target: 100}, runner)
        live = describe(project, runner)
        checker(live['status']['url'], version, code)
        if traffic(live) != {target: 100}:
            raise ValueError('Rollback traffic could not be confirmed')
        record.update(status='verified', url=live['status']['url'])
    except Exception:
        record['status'] = 'failed'
        if promoted and previous:
            try:
                set_traffic(project, previous, runner)
                if traffic(describe(project, runner)) != previous:
                    raise ValueError('Traffic restoration could not be confirmed')
                record['status'] = 'failed_previous_traffic_restored'
            except Exception:
                record['status'] = 'failed_recovery_required'
                raise
        raise
    finally:
        save(output, record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['deploy', 'rollback'])
    parser.add_argument('--project', required=True)
    parser.add_argument('--runtime-account', required=True)
    parser.add_argument('--image')
    parser.add_argument('--source-revision')
    parser.add_argument('--target-revision')
    parser.add_argument('--output', default='deployment-evidence/release.json')
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    validate(args.project, args.runtime_account)
    if args.operation == 'deploy':
        if not args.image or not args.source_revision:
            parser.error('deploy requires --image and --source-revision')
        planned = command(args.project, args.runtime_account, args.image, args.source_revision, existing=True)
        if not args.execute:
            print(json.dumps(dict(settings=CONFIG, command=planned,
                note='Plan only. Initial deployment omits --no-traffic; later updates verify a tagged candidate before promotion.'), indent=2))
            return
        record = deploy(args.project, args.runtime_account, args.image, args.source_revision, args.output)
    else:
        if not args.target_revision or not re.fullmatch(re.escape(CONFIG['service']) + r'-[a-z0-9-]+', args.target_revision):
            parser.error('rollback requires a concrete revision of the configured service')
        if not args.execute:
            print(json.dumps(dict(operation='rollback', project=args.project, target=args.target_revision,
                note='Plan only. Verify target identity and tagged URL before moving traffic.'), indent=2))
            return
        record = rollback(args.project, args.target_revision, args.output)
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
