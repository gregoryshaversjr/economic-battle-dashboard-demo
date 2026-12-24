"""Offline release simulations verify traffic is protected when checks fail."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cloud_run', ROOT / 'scripts/cloud_run.py')
cloud = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cloud)
PROJECT = 'portfolio-demo'
ACCOUNT = f'forecast-runtime@{PROJECT}.iam.gserviceaccount.com'
SHA = 'a' * 40
IMAGE = f"us-east1-docker.pkg.dev/{PROJECT}/ml-portfolio/{cloud.CONFIG['service']}@sha256:" + 'b' * 64
OLD = cloud.CONFIG['service'] + '-old'
NEW = cloud.CONFIG['service'] + '-new'


class FakeCloud:
    def __init__(self, existing=True):
        self.existing = existing
        self.allocation = {OLD: 100} if existing else {}
        self.tags = {}
        self.latest = OLD
        self.promotions = []

    def __call__(self, cmd):
        if cmd[1:4] == ['run', 'services', 'list']:
            return [{'metadata': {'name': cloud.CONFIG['service']}}] if self.existing else []
        if cmd[1:4] == ['run', 'services', 'describe']:
            entries = [dict(revisionName=rev, percent=percent) for rev, percent in self.allocation.items()]
            entries += [dict(revisionName=rev, tag=tag, url=f'https://{tag}---example.run.app') for tag, rev in self.tags.items()]
            return {'status': {'traffic': entries, 'url': 'https://example.run.app', 'latestReadyRevisionName': self.latest}}
        if cmd[1:3] == ['run', 'deploy']:
            self.latest = NEW
            self.tags['candidate'] = NEW
            if not self.existing:
                assert '--no-traffic' not in cmd
                self.allocation = {NEW: 100}
            else:
                assert '--no-traffic' in cmd
            self.existing = True
            return {}
        if cmd[1:4] == ['run', 'services', 'update-traffic']:
            if '--update-tags' in cmd:
                tag, rev = cmd[cmd.index('--update-tags') + 1].split('=')
                self.tags[tag] = rev
            if '--to-revisions' in cmd:
                self.allocation = dict((rev, int(percent)) for rev, percent in
                    (entry.split('=') for entry in cmd[cmd.index('--to-revisions') + 1].split(',')))
                self.promotions.append(deepcopy(self.allocation))
            return {}
        if cmd[1:4] == ['run', 'revisions', 'describe']:
            return {'metadata': {'labels': {'serving.knative.dev/service': cloud.CONFIG['service']}},
                'spec': {'containers': [{'env': [dict(name='MODEL_VERSION', value='gcp-' + 'c' * 12),
                    dict(name='CODE_REVISION', value='c' * 40)]}]}}
        raise AssertionError(cmd)


def test_success_pins_image_and_promotes_only_after_candidate_check(tmp_path):
    runner = FakeCloud()
    checked = []
    def checker(url, version, revision):
        checked.append(url)
        if 'candidate' in url:
            assert runner.allocation == {OLD: 100}
        assert version == 'gcp-' + SHA[:12] and revision == SHA
    result = cloud.deploy(PROJECT, ACCOUNT, IMAGE, SHA, tmp_path / 'record.json', runner, checker)
    assert result['status'] == 'verified'
    assert runner.allocation == {NEW: 100}
    assert len(checked) == 2
    assert result['image'] == IMAGE
    cmd = cloud.command(PROJECT, ACCOUNT, IMAGE, SHA, True)
    assert cmd[cmd.index('--min') + 1] == '0'
    assert cmd[cmd.index('--max') + 1] == '1'


def test_failed_candidate_never_changes_existing_traffic(tmp_path):
    runner = FakeCloud()
    def checker(*args):
        raise AssertionError('Wrong model identity')
    with pytest.raises(AssertionError):
        cloud.deploy(PROJECT, ACCOUNT, IMAGE, SHA, tmp_path / 'record.json', runner, checker)
    assert runner.allocation == {OLD: 100}
    assert runner.promotions == []
    assert json.loads((tmp_path / 'record.json').read_text())['status'] == 'failed'


def test_failed_post_promotion_check_restores_previous_split(tmp_path):
    runner = FakeCloud()
    runner.allocation = {OLD: 80, cloud.CONFIG['service'] + '-older': 20}
    previous = deepcopy(runner.allocation)
    def checker(url, *args):
        if 'candidate' not in url:
            raise OSError('Post-promotion request failed')
    with pytest.raises(OSError):
        cloud.deploy(PROJECT, ACCOUNT, IMAGE, SHA, tmp_path / 'record.json', runner, checker)
    assert runner.allocation == previous
    assert json.loads((tmp_path / 'record.json').read_text())['status'] == 'failed_previous_traffic_restored'


def test_first_deploy_records_that_no_prior_release_exists(tmp_path):
    runner = FakeCloud(existing=False)
    result = cloud.deploy(PROJECT, ACCOUNT, IMAGE, SHA, tmp_path / 'record.json', runner, lambda *args: None)
    assert result['previous_traffic'] == {}
    assert runner.allocation == {NEW: 100}


def test_manual_rollback_checks_saved_identity_before_switching(tmp_path):
    runner = FakeCloud()
    runner.allocation = {NEW: 100}
    checked = []
    def checker(url, version, revision):
        if 'rollback-check' in url:
            assert runner.allocation == {NEW: 100}
        assert version == 'gcp-' + 'c' * 12 and revision == 'c' * 40
        checked.append(url)
    result = cloud.rollback(PROJECT, OLD, tmp_path / 'record.json', runner, checker)
    assert result['status'] == 'verified'
    assert runner.allocation == {OLD: 100}
    assert len(checked) == 2


@pytest.mark.parametrize('image', [IMAGE.replace('@sha256:', ':tag-'), IMAGE.replace(PROJECT, 'other-project'), IMAGE.replace('us-east1', 'us-west1')])
def test_wrong_image_scope_is_rejected_before_any_cloud_call(image, tmp_path):
    with pytest.raises(ValueError):
        cloud.deploy(PROJECT, ACCOUNT, image, SHA, tmp_path / 'record.json',
            runner=lambda args: pytest.fail('Cloud call before validation'))


def test_plan_does_not_require_gcloud_or_contact_cloud():
    result = subprocess.run(['python3', str(ROOT / 'scripts/cloud_run.py'), 'deploy',
        '--project', PROJECT, '--runtime-account', ACCOUNT, '--image', IMAGE,
        '--source-revision', SHA], capture_output=True, text=True, check=True)
    plan = json.loads(result.stdout)
    assert plan['settings']['dataset_id'] == 'synthetic-demo'
    assert '--no-traffic' in plan['command']


def test_failed_recovery_is_reported_as_requiring_operator_action(tmp_path):
    class BrokenRecovery(FakeCloud):
        def __call__(self, cmd):
            if '--to-revisions' in cmd and cmd[cmd.index('--to-revisions') + 1] == OLD + '=100':
                raise OSError('Cloud API unavailable during recovery')
            return super().__call__(cmd)
    runner = BrokenRecovery()
    def checker(url, *args):
        if 'candidate' not in url:
            raise OSError('New revision failed')
    with pytest.raises(OSError):
        cloud.deploy(PROJECT, ACCOUNT, IMAGE, SHA, tmp_path / 'record.json', runner, checker)
    assert json.loads((tmp_path / 'record.json').read_text())['status'] == 'failed_recovery_required'


def test_bootstrap_uses_repo_ids_environment_and_branch_without_keys(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    import bootstrap_cloud_run
    planned = bootstrap_cloud_run.commands(PROJECT, '123456789', '1490696059', '46059983')
    oidc = next(cmd for cmd in planned if 'create-oidc' in cmd)
    condition = oidc[oidc.index('--attribute-condition') + 1]
    for scope in ['1490696059', '46059983', 'refs/heads/main', 'environment:cloud-run-production']:
        assert scope in condition
    assert not any('keys' in cmd for cmd in planned)
    assert not any('roles/owner' in cmd or 'roles/editor' in cmd for cmd in planned)
    with pytest.raises(ValueError):
        bootstrap_cloud_run.commands(PROJECT, '123456789', 'not-a-numeric-repository', '46059983')
