# Economic Battle Dashboard: versioned forecast serving

This production-development version separates offline model training from online prediction. It extends the household-spending course project using fictional data for the runnable public demo. Private records and saved financial results are not included. The existing hosted dashboard keeps its original Dockerfile and Render configuration; the prediction-only service uses Dockerfile.inference.

The original recent-average baseline, category-level linear regressions and random forest remain available. Historical evaluation is an offline workflow. The production server loads one explicit model release and never trains on a request.

```mermaid
flowchart LR
    D[Fictional data] --> T[Offline training and evaluation]
    T --> M[Immutable model release]
    M --> A[Prediction-only API]
    A --> U[Dashboard and API clients]
```

## Run locally

Use Python **3.11** for both training and serving. From this folder:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r config/requirements-ci.txt
python app/train_model.py --demo --version demo-v1 --dataset-id synthetic-demo --model-dir models
MODEL_VERSION=demo-v1 gunicorn --config app/gunicorn.conf.py inference_app:application
```

Open `http://127.0.0.1:8080/`. The dashboard displays the offline fictional evaluation and forecasts. Public upload controls lead to an explanation of the offline training workflow. To stop the server, press Ctrl+C. Gunicorn binds to `0.0.0.0`; use a firewall or change its bind address for a strictly local installation.

A fresh Git checkout has no releases because `models/` is gitignored. If a local `demo-v1` folder already exists, skip training or publish a new immutable version such as `demo-v2`.

The numerical and serving dependencies are pinned in `config/requirements-serving.txt`; CI dependencies are in `config/requirements-ci.txt`. Other requirements files were retained from the course copy for reference and are not the production setup instructions.

## Train and publish

`app/train_model.py` is an offline command. A new version creates:

```text
models/demo-v1/
  model.joblib       fitted category regressions and random forest
  manifest.json     version, dataset hash/ID, cutoff, feature order, runtime, checksums
  history.json      final 28 days needed for prediction features and the baseline
  analysis.json     offline evaluation and dashboard snapshot
```

Versions are immutable. Publishing `demo-v1` again fails; choose `demo-v2` for another release. Publication uses a temporary folder and atomic rename, with an exclusive version lock. A process killed during publication can leave a `.VERSION.lock`; confirm no training process is active before removing a stale lock.

Training records the Git revision when available. In a source folder without Git, set `CODE_REVISION` to an identifying revision or build label; otherwise it is explicitly recorded as `uncommitted-workspace`.

To train from complete, reviewed daily totals locally:

```sh
python app/train_model.py --daily-csv /path/to/daily.csv --dataset-id my-household --version household-v1 --model-dir /private/model-releases
```

The CSV must have a `date` column in YYYY-MM-DD form and one numeric, nonnegative expense-total column per category, with unique continuous days. At least 113 days are needed for the existing evaluation procedure. The caller is responsible for complete coverage. Model artifacts and snapshots can contain sensitive information even without raw statements.

**The public production entry point accepts only fictional releases.** Private releases can be evaluated with `ModelRelease` offline; authenticated private serving is a separate follow-up. A dataset ID prevents accidental cross-dataset predictions; it is not authentication. The original local/hosted course tools remain in `app/server.py` and `app/hosted_app.py`; they retain analysis/backtesting workflows that can fit models and are not the production entry point or Docker command.

## Prediction API

```sh
curl -s http://127.0.0.1:8080/api/predict \
  -H 'Content-Type: application/json' \
  -d '{"dataset_id":"synthetic-demo"}'
```

This loads no new file and fits no estimator: each worker caches the explicitly selected version at initialization. Default predictions use its saved 28-day history. The response includes `model_version`, `dataset_id`, `training_end`, `forecast_start`, `forecast_end`, and category/household forecasts for all three methods.

An optional `daily_totals` array supplies 28-730 complete consecutive daily rows. Each row has a `date` and exactly the trained category columns. Values must be finite, nonnegative numbers, not strings or booleans. Category order in JSON may differ; the trained order is restored. History cannot end before the model's training cutoff. New history updates prediction features only, not fitted coefficients or trees. Do not use a household-specific model for unrelated data.

| Route | Purpose |
|---|---|
| `GET /api/health` or `/api/ready` | Readiness and selected version; missing/incompatible artifacts return 503 |
| `GET /api/model` | Release provenance and compatibility metadata |
| `POST /api/predict` | Prediction from the selected fitted release |
| `GET /api/runs/latest` | Saved offline fictional evaluation and dashboard results |
| `POST /api/analyze` with `{"mode":"demo"}` | Compatibility route returning that saved evaluation, without retraining |

Malformed requests return 422, wrong content types 415, oversized/empty requests 413, and cross-origin requests 403. The model directory is never served as a downloadable static route.

The loader checks file checksums, Python major/minor and numerical-library versions, feature schema/order, categories, and cutoff. **Only load releases from a trusted local training process.** joblib deserialization can execute Python; checksums detect corruption and do not authenticate a malicious artifact. No endpoint accepts model uploads or artifact paths.

When feature definitions change, increment `FEATURE_SCHEMA_VERSION` and train a new release. An existing artifact must not silently acquire a different preprocessing definition.

## Test and smoke-check

```sh
python -m pytest -c config/pytest.ini
node --test tests/test_forecast_plan.cjs
python scripts/smoke_inference.py --url http://127.0.0.1:8080 --version demo-v1
```

Lifecycle tests patch estimator fitting to fail, then load a release, start the API and request predictions repeatedly. They also check artifact round trips against offline predictions, corrupted files and incompatible runtimes, immutable versions, dataset isolation, invalid histories, readiness failure, and consistent forecast totals. Existing course tests exercise legacy ingestion, storage, analysis and UI behavior.

## Docker

```sh
docker build --file Dockerfile.inference --build-arg MODEL_VERSION=demo-v1 --build-arg CODE_REVISION=local-build -t forecasting-app:demo-v1 .
docker run --rm -p 127.0.0.1:8080:8080 forecasting-app:demo-v1
```

`Dockerfile.inference` has a training stage that creates a fresh fictional model. The runtime stage copies that release and runs the prediction-only WSGI entry point as a non-root user. Local models, databases, statements and datasets are excluded by the build-context allowlist. The runtime does not receive the training CLI. It includes the shared forecasting module, but tests verify that the serving path does not call its fitting functions.

`MODEL_DIR` and `MODEL_VERSION` select the release. Changing the environment or files does not hot-swap a running worker; restart with another immutable version to switch or roll back. For a rollback demonstration, retain the previous image tag and run it again. This milestone adds the release/serving boundary and CI, not automated deployment or monitoring.

## GitHub Actions

`.github/workflows/ci.yml` runs on pushes to main, pull requests and manual dispatch:

1. Install Python 3.11, Node 22, test dependencies and the OCR tool.
2. Run Python regression/lifecycle tests and JavaScript checks.
3. Train a fictional `ci-COMMIT_SHA` release and smoke-test Gunicorn.
4. After tests pass, build the Docker image, start it and run the same HTTP checks against the container.
5. Preserve the Python test report and collect container logs on failure.

It uses read-only repository permissions and needs no cloud credentials or registry secrets. It does not push images or deploy a website. Full training stays outside prediction requests; a small, deterministic fictional training run is appropriate for this CI milestone. Larger real-data training should have its own workflow later.

See `docs/VERIFICATION.md` for recorded local and GitHub-hosted verification. The existing `RELEASE_MANIFEST.json` describes the earlier hosted release, not this new prediction-service image.

## Prepared API deployment

`deploy/render.forecasting.yaml` describes a separate fictional forecasting API with manual deploys, one instance, an explicit model version, and readiness checks. It has not been applied. Read [the cost estimate and deployment procedure](docs/DEPLOYMENT.md) before approving resource creation. The existing root `render.yaml` continues to describe the hosted dashboard.
