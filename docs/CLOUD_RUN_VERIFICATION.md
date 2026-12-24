# Cloud Run preparation: verification record

This record describes local preparation. Google Cloud account setup and actual cloud deployment remain pending.

| Check | Observed result |
|---|---|
| Full Python suite | 123 passed; 20 existing scikit-learn column-vector warnings |
| JavaScript checks | 5 passed |
| Workflow syntax | YAML, shell blocks, and inline Python parsed locally |
| Release-controller simulations | Candidate failure preserves existing traffic; failed post-promotion verification restores the prior split; failed recovery is reported explicitly |
| Manual rollback simulation | Target model/code identity checked before traffic is moved |
| Bootstrap plan | Numeric repository/owner, main branch, and GitHub environment constrain federation; no account keys generated |
| Native Gunicorn HTTP smoke | Readiness, repeatable predictions, source/model version, same-origin POST, snapshot identity, and dataset rejection passed |
| HTTPS proxy simulation | Forwarded HTTPS with a matching browser Origin returned HTTP 200 |
| Request logging | 28 structured local events verified, including a rejected request |
| Small warm benchmark | 20 requests, concurrency 2, zero failures; approximately 15.2 ms p95 on this local ARM64 process |

Local Python was 3.11.17. The native benchmark followed warm-up, used an otherwise small local workload, and did not enforce Cloud Run CPU/memory limits. It is not a Linux container benchmark, production load test, cloud-latency result, or capacity guarantee. Generated local models and raw evidence remain outside Git.

The local sandbox initially prevented six API tests from binding loopback ports. The suite passed after those tests ran with localhost access. The live smoke check also identified the older main-branch script's missing source-revision option; that option and its manifest check are now implemented.

GitHub-hosted Docker validation and cloud credentials/permissions require their own observed results. Preserve the Actions run links and deployment evidence when those checks run. Do not claim a completed cloud deployment or hosted rollback from these local simulations.
