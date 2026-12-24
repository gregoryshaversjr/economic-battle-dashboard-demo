# Cloud Run: initial cost review

Scope: one forecasting demo in `us-east1`, request-based billing, 1 vCPU, 512 MiB, zero minimum instances. Builds run in GitHub Actions. Models and fictional history stay inside the container image. No account billing screen has been inspected yet.

## Illustrative low-traffic month

Assumptions: 1,000 requests; **10,000 total billed instance-seconds** including startup/shutdown and active request time; no other workloads consuming the account's compute allowances; 3 GiB-month of retained container-image storage; logs below 1 GiB; and North American internet egress within the published free allowance. These are planning inputs, not observed traffic or a spending cap.

| Item | Published allowance/rate | Result under these assumptions |
|---|---|---|
| Cloud Run CPU | 180,000 vCPU-seconds/month free at Tier 1 pricing | 10,000 vCPU-seconds fits the allowance |
| Cloud Run memory | 360,000 GiB-seconds/month free at Tier 1 pricing | 5,000 GiB-seconds fits the allowance |
| Requests | 2 million/month free | 1,000 fits the allowance |
| Artifact Registry | First 0.5 GiB-month free; approximately $0.10/GiB-month afterward | About $0.25 for 3 GiB-month if the free allowance is unused |
| Cloud Logging | First 50 GiB/project/month free, with standard retention | Below the allowance |
| Managed Cloud Run platform metrics | Non-chargeable managed metrics | No custom metric ingestion planned |
| Same-region image delivery | No Artifact Registry transfer charge within the same location | Registry and service both in `us-east1` |

Under these specific assumptions, the illustrated GCP charge is approximately **$0.25/month before tax**, predominantly image storage. Actual retained bytes, regional rates, free-tier sharing, extra services, egress, and traffic can change it. A **$10/month planning target** provides room for this small demo, but is not a guaranteed maximum or an approved account charge.

Sources: [Cloud Run pricing](https://cloud.google.com/run/pricing), [Artifact Registry pricing](https://cloud.google.com/artifact-registry/pricing), [Observability pricing](https://cloud.google.com/products/observability/pricing), and [Cloud Run monitoring](https://docs.cloud.google.com/run/docs/monitoring).

## Additional costs to check

- GitHub Actions minutes, artifact storage, and any repository/account limits. Deployment has not been run or priced against the user's account allowance.
- Additional retained images and optional image scanning. Neither automatic scanning nor a paid scanning service is enabled by this plan.
- Internet egress, extended log retention, optional uptime checks/alerts, paid custom metrics, or additional services.
- An always-warm instance would introduce idle compute charges; the proposed minimum is zero.
- RAG/CNN services and any GPU training are separate future estimates.

## Before applying resources

Confirm the project and billing account, inspect existing allowance consumption, estimate stored image size, and review the intended traffic and monthly target. Configure alerts and supported spend controls. An alerts-only budget and maximum-instance settings do not guarantee a total spending cap. [Billing budget documentation](https://docs.cloud.google.com/billing/docs/how-to/budgets)

No billed resources should be described as active until the account-side setup and deployment are actually verified.
