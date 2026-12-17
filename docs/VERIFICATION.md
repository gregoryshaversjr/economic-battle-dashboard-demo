# Verification of the first production ML milestone

Checked locally on December 16, 2026, using a newly created Python 3.11 environment installed from `config/requirements-ci.txt`, without access to packages in the user's existing environment.

| Check | Observed result |
|---|---|
| Full Python regression and lifecycle suite | **109 passed**, 24.51 seconds |
| JavaScript planning suite | **5 passed** |
| Saved artifact | Generated `models/demo-v1`, scoped to `synthetic-demo` |
| Reloaded prediction versus original course implementation | All category predictions for all three methods match, `rtol=1e-10`, `atol=1e-8` |
| No fitting during serving | Tests replace estimator `.fit()` methods with failures before API startup and repeated prediction requests; passed |
| Invalid/corrupt/incompatible releases and histories | Rejected in lifecycle tests |
| Real HTTP process | Gunicorn 27.0.1 started and loaded the saved release; smoke checks passed twice, including after final configuration changes |
| HTTP smoke checks | Readiness, version identity, repeated identical predictions, dashboard snapshot, and rejection of a different dataset ID passed |
| Workflow file | YAML parsed; triggers, read-only permissions, and test-before-Docker job dependency checked |
| Docker image build/run | **Not executed locally: Docker is not installed** |
| GitHub-hosted Actions run | **Not executed: GitHub-hosted verification is pending on this review branch** |

The full suite reported 20 existing scikit-learn column-vector warnings from legacy single-category household-hosting fixtures. There were no failed or skipped tests in the final run. Early sandboxed HTTP checks could not bind local sockets; the final suite ran with localhost socket access and passed.

The saved fictional release has dataset SHA-256 `e7ae2434164c85d92baa0856a7ed5a4d6bccd0ddc2763567cb665cb97d2aa26f`, training cutoff September 30, 2026, and forecast dates October 1-14, 2026. These are fictional demonstration dates, not a new real-household accuracy result. The manifest records an uncommitted workspace because this development copy is not yet a Git repository.

The runtime's default configuration and container use `inference_app:application`. The original analysis/backtesting entry points are retained as legacy tools and still fit models when explicitly used. Public serving intentionally accepts only fictional releases; authenticated private model serving, new real-data evaluation, monitoring, automatic deployment and measured load testing are outside this milestone.

The GitHub workflow is configured to run the tests, train a fictional release, build the Docker image, run it, and execute HTTP smoke checks. Its presence and YAML validation do not establish that those Linux/container steps have passed. Push this folder as the repository root to obtain that evidence before claiming a successful GitHub Actions/Docker run on the resume.
