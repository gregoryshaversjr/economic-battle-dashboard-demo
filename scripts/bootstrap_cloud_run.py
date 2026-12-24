"""Print one-time Cloud Run/IAM setup commands; --execute applies them after billing review.

Creates a dedicated repository and identities, not a billed Cloud Run service.
Does not create a project, link billing, generate keys, or change GitHub settings.
"""
import argparse
import json
import re
import subprocess

from cloud_run import CONFIG, validate


def commands(project, number, repo_id, owner_id):
    runtime = f'forecast-runtime@{project}.iam.gserviceaccount.com'
    deployer = f'forecast-deploy@{project}.iam.gserviceaccount.com'
    validate(project, runtime)
    if any(not re.fullmatch(r'[1-9][0-9]*', value) for value in [number, repo_id, owner_id]):
        raise ValueError('Use numeric project, repository, and owner IDs')
    common = ['--project', project, '--quiet']
    condition = (f"assertion.repository_id=='{repo_id}' && assertion.repository_owner_id=='{owner_id}'"
                 " && assertion.ref=='refs/heads/main'"
                 " && assertion.sub=='repo:gregoryshaversjr/economic-battle-dashboard-demo:environment:cloud-run-production'")
    principal = f'principalSet://iam.googleapis.com/projects/{number}/locations/global/workloadIdentityPools/github/attribute.repository_id/{repo_id}'
    return [
        ['gcloud', 'services', 'enable', 'run.googleapis.com', 'artifactregistry.googleapis.com',
         'iam.googleapis.com', 'iamcredentials.googleapis.com', 'sts.googleapis.com',
         'monitoring.googleapis.com', 'logging.googleapis.com', *common],
        ['gcloud', 'artifacts', 'repositories', 'create', CONFIG['repository'], '--repository-format=docker',
         '--location', CONFIG['region'], '--immutable-tags', *common],
        ['gcloud', 'iam', 'service-accounts', 'create', 'forecast-runtime', *common],
        ['gcloud', 'iam', 'service-accounts', 'create', 'forecast-deploy', *common],
        ['gcloud', 'projects', 'add-iam-policy-binding', project, '--member', 'serviceAccount:' + deployer,
         '--role', 'roles/run.admin', '--condition=None', '--quiet'],
        ['gcloud', 'artifacts', 'repositories', 'add-iam-policy-binding', CONFIG['repository'], '--location', CONFIG['region'],
         '--member', 'serviceAccount:' + deployer, '--role', 'roles/artifactregistry.writer', *common],
        ['gcloud', 'iam', 'service-accounts', 'add-iam-policy-binding', runtime,
         '--member', 'serviceAccount:' + deployer, '--role', 'roles/iam.serviceAccountUser', *common],
        ['gcloud', 'iam', 'workload-identity-pools', 'create', 'github', '--location=global', *common],
        ['gcloud', 'iam', 'workload-identity-pools', 'providers', 'create-oidc', 'forecasting',
         '--workload-identity-pool=github', '--location=global', '--issuer-uri=https://token.actions.githubusercontent.com',
         '--attribute-mapping=google.subject=assertion.sub,attribute.repository_id=assertion.repository_id',
         '--attribute-condition', condition, *common],
        ['gcloud', 'iam', 'service-accounts', 'add-iam-policy-binding', deployer,
         '--member', principal, '--role', 'roles/iam.workloadIdentityUser', *common],
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True)
    parser.add_argument('--project-number', required=True)
    parser.add_argument('--repository-id', required=True)
    parser.add_argument('--owner-id', required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    planned = commands(args.project, args.project_number, args.repository_id, args.owner_id)
    if args.execute:
        result = subprocess.run(['gcloud', 'billing', 'projects', 'describe', args.project, '--format=json'],
                                check=True, capture_output=True, text=True)
        if not json.loads(result.stdout).get('billingEnabled'):
            raise SystemExit('Selected project has no enabled billing account')
        result = subprocess.run(['gcloud', 'projects', 'describe', args.project, '--format=value(projectNumber)'],
                                check=True, capture_output=True, text=True)
        if result.stdout.strip() != args.project_number:
            raise SystemExit('Project ID and number do not match')
        for cmd in planned:
            subprocess.run(cmd, check=True)
    variables = dict(GCP_PROJECT_ID=args.project,
        GCP_RUNTIME_ACCOUNT=f'forecast-runtime@{args.project}.iam.gserviceaccount.com',
        GCP_DEPLOY_ACCOUNT=f'forecast-deploy@{args.project}.iam.gserviceaccount.com',
        GCP_WIF_PROVIDER=f'projects/{args.project_number}/locations/global/workloadIdentityPools/github/providers/forecasting')
    print(json.dumps(dict(executed=args.execute, commands=planned, github_environment_variables=variables), indent=2))


if __name__ == '__main__':
    main()
