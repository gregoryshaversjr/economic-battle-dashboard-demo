# Forecasting API deployment preparation

Configuration prepared for review; no hosting resources created. Prices checked December 16, 2026. Creating the service requires the user's approval of the provider's displayed total.

## Cost to review

| Option | Monthly compute | Memory | Use |
|---|---:|---:|---|
| Free | $0 | 512 MB | Demo with idle sleep and free-tier limits |
| Prepared: `0.5c-512mb` | **$7** | 512 MB | One paid API instance |
| Larger: `1c-2g` | $25 | 2 GB | An option if measured memory/load requires it |

The prepared service adds **$7/month before tax and usage charges**, incremental to existing services. It adds no database, disk, paid domain, autoscaling, or preview instances. No workspace upgrade is needed: Hobby is $0/month; choosing Pro would add $25/month. Hobby includes 5 GB of bandwidth per workspace. [Published prices](https://render.com/pricing.md).

Hobby also includes 500 Starter pipeline minutes monthly, shared across the workspace. Overage can add charges. Confirm remaining allowances and the pipeline spend limit in the billing screen before creating the service. The pipeline limit controls build overage, not the entire hosting bill. [Pipeline billing](https://render.com/docs/build-pipeline).

Free services sleep after 15 idle minutes and can take about a minute to resume. They share 750 monthly free instance hours. To select this option, change `plan` to `free` before review. [Free service limitations](https://render.com/docs/free).

The Render account is not connected in this chat, so existing invoices, credits, usage, service names, and the checkout total have not been inspected. These are public-rate estimates. No resources or billing settings were changed.

## Prepared service

| Setting | Value |
|---|---|
| Blueprint path | `deploy/render.forecasting.yaml` |
| New service name | `economic-battle-forecast-api` |
| Source branch | `main`, after this preparation PR is reviewed and merged |
| Region | Virginia |
| Dockerfile / context | `./Dockerfile.inference` / repository root |
| Process | Dockerfile CMD: `gunicorn --config app/gunicorn.conf.py inference_app:application` |
| HTTP binding | `0.0.0.0:10000` through `PORT` |
| Readiness | `/api/ready` |
| Model directory / version | `/opt/models` / `forecast-demo-v1` |
| Deploy policy | Manual; service and Blueprint previews disabled |
| Persistence | Model and fictional history baked into the image; no disk or database |

Create a **new Blueprint** with this explicit path, leaving the existing dashboard Blueprint on its original `render.yaml`. Confirm the new service name is unused. A custom Blueprint path is supported. [Blueprint reference](https://render.com/docs/blueprint-spec).

`autoDeployTrigger: "off"` disables subsequent automatic deploys. **Applying the Blueprint still provisions resources and can start the first build**; it is not a dry run. That step remains pending approval.

Render translates service environment values into Docker build arguments. The Dockerfile uses `MODEL_VERSION` during training and in the runtime stage, so the selected release exists in the image. The trainer records `RENDER_GIT_COMMIT` as its source revision; an explicit `CODE_REVISION` remains an override. [Docker environment translation](https://render.com/docs/docker), [default commit variable](https://render.com/docs/environment-variables).

Each build trains only the small fictional demo offline. Prediction requests load the saved release without training. For a model change, use a new version such as `forecast-demo-v2` and retain the previous deployed image. Identify an exact release by its model version and manifest `code_revision`, because a version label can exist in successive images.

## Validation

Validate the YAML against [Render's published JSON Schema](https://render.com/schema/render.yaml.json). Structural validation does not check account-specific availability or billing.

The PR's Actions workflow exercises the Render commit build argument and runs the container with 512 MiB RAM, no additional swap, half a CPU, port 10000, and one numerical-library thread. It checks readiness, repeatable predictions, dataset isolation, model version, and source revision. Passing establishes startup and basic prediction behavior under these limits; it is not a load benchmark or a hosted-memory guarantee.

## Apply and verify after approval

1. Review and merge the preparation PR after Actions passes.
2. Inspect the selected Render workspace, existing service names, included usage, and billing. Review the proposed service and full displayed total with the user before resource creation. Set an agreed pipeline spend limit.
3. Create a separate Blueprint from `main` using `deploy/render.forecasting.yaml`. Review that it proposes only the API service, then apply the approved plan. No API key, registry credential, or private dataset is required by this fictional API.
4. Wait for a healthy deployment. Get the actual service URL and commit SHA from Render; the YAML name does not guarantee a public hostname.
5. Verify the live service:

```sh
python scripts/smoke_inference.py \
  --url https://ACTUAL-SERVICE-HOSTNAME.onrender.com \
  --version forecast-demo-v1 \
  --revision FULL_DEPLOYED_GIT_SHA
```

6. Save the deployment URL, commit, and smoke-check output. Inspect hosted memory before increasing concurrency. To roll back, redeploy the previous known-good image and check its previous model version and revision. Automatic deployment, monitoring, and measured load testing are later milestones.
