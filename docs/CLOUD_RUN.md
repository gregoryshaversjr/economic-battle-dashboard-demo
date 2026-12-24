# Forecasting on Google Cloud Run

Status: deployment code is prepared; Google Cloud provisioning and hosted verification are pending. This runbook supersedes the Render proposal for this new service. The existing Mac-hosted service is a separate deployment.

## Initial release

- Service: `economic-battle-forecast-api`; region: `us-east1`.
- Request-based CPU billing; 1 vCPU, 512 MiB, concurrency 4, 30-second request timeout.
- Minimum instances 0; service and revision maximum 1. These limits constrain scaling, not total spending.
- Startup probe: `/api/ready`; liveness: `/api/health`.
- Public HTTPS demo with the fixed fictional `synthetic-demo` dataset.
- Model and fictional history baked into the image. Container filesystem persistence is unnecessary for this release.
- No Cloud SQL, GPU, VPC connector, paid domain, load balancer, or Cloud Build job in this initial design.

Cloud Run runs Linux AMD64 containers; the GitHub Ubuntu runner builds that architecture. A direct Apple Silicon build would need an explicit Linux AMD64 target. [Container contract](https://docs.cloud.google.com/run/docs/container-contract)

## Cost review before provisioning

See [CLOUD_RUN_COSTS.md](CLOUD_RUN_COSTS.md). The account, project, existing free-tier consumption, and actual image storage must be checked before applying resources. The configuration is not a guarantee of a free bill.

## One-time setup

1. Choose a dedicated Google Cloud portfolio project and link the approved billing account. Confirm the project ID and numeric project number. A dedicated project limits the scope of the deployment identity's Cloud Run administration role.
2. In GitHub, confirm this repository's numeric ID and owner ID through the repository API. The owner currently verified through the connector is `gregoryshaversjr` (numeric ID `46059983`). The selected repository ID is `1490696059`, verified through the GitHub connector; the similarly named repository under `gshavers313` is a different repository.
3. Run from an authenticated Cloud Shell or Google Cloud CLI installation, first without `--execute`:

```sh
python3 scripts/bootstrap_cloud_run.py \
  --project YOUR_PROJECT_ID \
  --project-number YOUR_PROJECT_NUMBER \
  --repository-id 1490696059 \
  --owner-id 46059983
```

The JSON output contains the exact setup commands and required GitHub environment variables. After account/cost review, `--execute` checks project identity and billing, enables the necessary APIs, and applies those commands. It does not create or link a billing account. Setup expects new resource names; if interrupted or names already exist, inspect existing resources before continuing the remaining commands.

It creates an Artifact Registry repository, a runtime service account with no additional data-access grants, a deployment service account, and GitHub Workload Identity Federation. The deployment account receives Cloud Run Admin in this dedicated project, repository-scoped Artifact Registry Writer, and permission to act as the one runtime account. The OIDC condition restricts the numeric repository/owner IDs, `main`, and the `cloud-run-production` GitHub environment. No service-account keys are generated. [Federation guidance](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)

4. Create the GitHub environment `cloud-run-production`, restrict deployment branches to `main`, and set the four variables printed by the bootstrap command. They are identity identifiers, not credential JSON. Optional environment reviewers can provide a release review step.
5. Configure billing alerts and any supported spend controls after confirming current account capabilities. Ordinary alert budgets do not cap spending. [Budget behavior](https://docs.cloud.google.com/billing/docs/how-to/budgets)

## Deploy a release

After the PR is reviewed and merged, dispatch **Deploy or roll back forecasting on Cloud Run** from `main` with operation `deploy`.

The workflow:

1. Validates environment settings, runs Python/JavaScript checks, and builds a model named `gcp-<12-character-source-SHA>` using only fictional data.
2. Starts the exact Docker image under the proposed CPU/memory limits and runs the HTTP smoke check.
3. Authenticates using short-lived federation credentials, pushes a unique immutable tag to Artifact Registry, and resolves the image digest.
4. Deploys that digest with a `candidate` tag. On updates, existing main-URL traffic stays on its current concrete revisions during candidate verification.
5. Checks readiness, model/source identity, repeatable predictions, browser-origin POST behavior, snapshot identity, and rejection of a different dataset.
6. Moves traffic to the tested concrete revision, checks again, and confirms the allocation. If a post-promotion check fails, it attempts to restore the previous traffic map and records whether restoration succeeded. This confirms traffic allocation, not the health of the previous release.
7. Records a small warm benchmark: 20 requests, concurrency 2. This is an observed sample, not a capacity or uptime claim. It does not measure cold-start latency.
8. Uploads release evidence, benchmark output, and test results to the Actions run. Artifact retention follows the repository's configured policy.

Initial deployment has no previous revision to protect or restore: the main URL may point to that first revision while it is being verified. Startup probes still gate container startup. A failed first deployment needs inspection, a corrected release, or explicit service removal. Later updates use no-traffic candidate verification. [Cloud Run traffic controls](https://docs.cloud.google.com/run/docs/rollouts-rollbacks-traffic-migration)

Only the manual dispatch workflow deploys to GCP. Pull-request CI does not provision cloud resources. Image tags include source SHA, run ID, and attempt; release records retain the exact digest. A repeated build of the same source can have a different digest, so model labels alone do not identify a container image.

## Monitoring and verification

Cloud Run's service Metrics view provides request counts, response codes, latency, instance count, CPU, and memory. Begin with those managed metrics; a custom monitoring stack is unnecessary for this release. [Monitoring](https://docs.cloud.google.com/run/docs/monitoring)

The application emits JSON request logs with request ID, normalized route, status, duration, model version, source revision, and Cloud Run revision. It omits request bodies, query strings, authorization headers, raw unknown paths, and client IPs. A returned `X-Request-ID` links an observed response to its event. Gunicorn's raw access log stays disabled to avoid duplicating URLs; error logs remain enabled.

Gunicorn trusts forwarded protocol headers inside Cloud Run because its ingress proxy terminates HTTPS. Local direct serving keeps the default loopback proxy restriction. The HTTP smoke check sends a same-origin browser POST, so a proxy/scheme mismatch fails deployment verification.

Useful Logs Explorer filter:

```text
resource.type="cloud_run_revision"
resource.labels.service_name="economic-battle-forecast-api"
jsonPayload.event="http_request"
```

After the first deployment, create an error-rate alert and inspect its notification route in the selected account. Independently verify the public URL from another device/network and measure cold-start versus warm requests. Keep technical latency/failure monitoring separate from forecast-quality evaluation: the fictional fixed-history demo establishes serving behavior, not prospective household forecast accuracy.

## Roll back

Retain the known-good concrete revision name and its release evidence. Dispatch the same workflow with `operation=rollback` and that `target_revision`.

The controller reads the target's saved model/code identity, checks it belongs to this service, tests a `rollback-check` tagged URL, then assigns it 100% traffic and tests the main URL. A failed post-switch test attempts to restore the preceding allocation. If recovery cannot be confirmed, the evidence records `failed_recovery_required`; inspect the Cloud Run service immediately.

The first live rollback demonstration requires two successfully deployed revisions. Offline simulations are not evidence that a hosted rollback already occurred. Keep the referenced container images and artifacts available while they remain recovery candidates.

## What remains before claiming cloud deployment

- Selected project, billing review, identities, and repository configuration applied.
- Successful GitHub Docker build and deploy workflow run for the final commit.
- Public HTTPS smoke checks and account-side logs/metrics observed.
- A measured workload with machine/service settings recorded.
- Two releases and a live rollback demonstration.
- Alert behavior and independent external availability verified.

These are completion criteria, not claims that the pending deployment has already passed.
