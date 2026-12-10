# Synthetic-only hosted demo

Status: prepared and tested through the WSGI application. No hosting account, paid service, public URL or deployment has been created. Provider/cost selection remains pending. No real financial records are included.

## Two modes

Local: VS Code Live Server on port 5500 plus server.py on 8765. Reviewed CSV import remains available locally.
Hosted: hosted_app.py WSGI behind Gunicorn, one worker with four threads. Website and API share one origin; no browser localhost URL. Public import.html explains imports are disabled, and the backend independently rejects all requests except the exact synthetic-demo payload. No login is required because all served data is fictional. Never use this public mode for personal financial data.

## Container hosting

From final_project, build with `docker build -t economic-battle-demo .`. Run with `docker run --rm -p 8080:8080 -v battle-demo-data:/data economic-battle-demo`, then visit http://localhost:8080. PORT defaults to 8080. On a host, attach persistent storage at /data and set DEMO_DATABASE_PATH=/data/battle.db. The app runs as uid 10001; the mounted directory must be writable by that user. Use one application instance with this SQLite volume; do not horizontally scale a shared database file.

The Dockerfile copies only application modules, six allowed frontend assets and dependency manifests. It does not copy local databases, statements, reports, archives or source references. .dockerignore additionally excludes those paths. The served static-file allowlist prevents filesystem traversal/database downloads. TLS/HTTPS must be provided by the hosting platform.

Alternative non-container process: install requirements-hosting.txt and run `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 hosted_app:application`. Use Python 3.14 (the lock was developed with this version), a writable separate database path, persistent disk, HTTPS and health check /api/health.

## Database lifecycle

First request seeds the dedicated public database with a measured synthetic experiment. Later requests reuse it; there is no public write/import/delete endpoint and no repeated fitting per visitor. Initialization is serialized within the single worker. Each fresh process reads the persisted snapshot. It refuses a latest record that is not synthetic demo data. Do not point DEMO_DATABASE_PATH at the local import database. Model changes do not automatically recompute snapshots; reseeding requires an intentional fresh demo database.

## Release checks still needed

- Select provider and verify current price including persistent disk.
- Build container and verify dependency installation on target Linux/Python image.
- Confirm persistent disk permissions, HTTPS and restart persistence on host.
- Verify hosted browser flow and mobile layout.
- Review packaged files before publishing code; exclude private databases/statements.

Automated tests verify WSGI routes, public import rejection, no database growth, static-file boundaries, restoration in a new app instance and refusal to expose a user-data database. Docker image build and actual hosting are not claimed as verified.

## Prepared Render release

render.yaml defines one Docker web service on 0.5c-512mb and a 1 GB disk mounted at /data. Published base pricing checked December 9, 2026: $7/month compute + $0.25/month disk, Hobby workspace $0/month; taxes/usage can add charges. Source: https://render.com/pricing.md. No paid resources created.

Run `python scripts/package_release.py` to create release/economic-battle-demo.zip and a SHA-256 manifest from an explicit 23-file allowlist. Unzip into a dedicated Git repository root; do not upload the entire local workspace. The package contains source code and synthetic demo assets, not any database. Select this repo as a Render Blueprint source and inspect the resource/cost summary before approval.

Actual Gunicorn 23 startup on the local Mac verified: health, website, synthetic SQLite result retrieval and 403 import rejection. Docker/Linux image build is still unverified (Docker unavailable). Render is currently at its sign-in page. Connected GitHub can read existing repos, but no matching project repository was found; local gh login is invalid. Repository creation/connection and Render sign-in remain required before deployment.
