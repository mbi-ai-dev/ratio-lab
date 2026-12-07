# court-bench

Web application of **court-bench**: *Under what practical conditions can an LLM act as a
reliable and reviewable epistemic actor in legal reasoning?* Regulatory review cases of the
VfGH (Art 139 B-VG) are the test case; the court's carrying reasons are the reference, not
the target. Models are evaluated on five dimensions: knowledge acquisition, knowledge
representation, legal inference, justification/reviewability and reliability (see
[docs/analysis-plan.md](docs/analysis-plan.md)).

| Document | Content |
| --- | --- |
| [docs/architecture.md](docs/architecture.md) | How the application is built |
| [docs/analysis-plan.md](docs/analysis-plan.md) | How every metric is computed (frozen with the protocol) |

**Status:** all planned stages are built (see the roadmap in `docs/architecture.md` §12).

| Stage | What it adds |
| --- | --- |
| 1 | Login, providers and models with test calls, users, container setup |
| 2 | RIS import, input/reference split, outcome per provision, review and release |
| 3 | Condition A: versioned prompts, orders with preview, cost estimate and snapshot, background worker with progress, pause, resume, cancel, retry and cost caps |
| 4 | Condition B (norm texts at the Stichtag, reviewed per case) and C (RIS legislation MCP server, tool limit and log) |
| 5 | Evaluation: reference checklists with expert review, judges with citation check in the RIS, calibration queue, opposing reasonings, contamination probe |
| 6 | Analysis: analysis plan and metrics, dashboard (figures 1–4), export, Freeze protocol and Publish results |

Before the study runs: the legal expert approves the draft prompts, and the study
repository is set up (see *Study repository* below).

## Configuration

- **Providers and models:** `config/providers.yaml` (start from
  `config/providers.example.yaml`). Every provider is an OpenAI-compatible endpoint.
- **Secrets** are never in the config. Each is read from `/run/secrets/<NAME>` or the
  environment variable `<NAME>`:

  | Secret | Purpose |
  | --- | --- |
  | `BENCH_SESSION_SECRET` | Signs the login cookie (required unless dev login) |
  | `BENCH_OIDC_CLIENT_SECRET` | OIDC login (e.g. an SSO) |
  | `UNIAI_API_KEY`, `OPENROUTER_API_KEY`, … | Whatever `api_key_secret` names in `providers.yaml` |
  | `RIS_MCP_API_KEY` | Shared by `bench ris-mcp` and the worker (condition C) |
  | `STUDY_REPO_DEPLOY_KEY` | SSH deploy key with write access to the study repository only (optional) |

- **Settings** (environment, prefix `BENCH_`): `BENCH_DATA_DIR` (`/data`), `BENCH_CONFIG`
  (`/config/providers.yaml`), `BENCH_SECRETS_DIR` (`/run/secrets`), `BENCH_DATABASE_URL`
  (default SQLite in the data dir), `BENCH_PUBLIC_URL`, `BENCH_OIDC_ISSUER`,
  `BENCH_OIDC_CLIENT_ID`, `BENCH_ADMIN_EMAILS` (comma-separated), `BENCH_DEV_LOGIN`,
  `BENCH_COST_CAP_TOTAL_USD` (spending limit over all orders), `BENCH_WORKER_CONCURRENCY`
  (LLM calls in flight, default 8), `BENCH_RIS_MCP_URL` (default `http://ris-mcp:8000/mcp`),
  `BENCH_RIS_MCP_ALLOWED_HOSTS` (host check of the MCP server, comma-separated),
  `BENCH_STUDY_REPO_URL` and `BENCH_STUDY_REPO_BRANCH` (default `main`) for the study
  repository, `BENCH_GIT_COMMIT` (set at image build) and `BENCH_IMAGE_DIGEST` (set when
  running a released image); both are recorded in the frozen
  protocol.

## Study repository

Freeze protocol and Publish results (page *Studie*) commit to a separate git repository
below `studies/<slug>/` and push an annotated tag (`<slug>-protocol-vN`,
`<slug>-results-vN`). Set `BENCH_STUDY_REPO_URL` (e.g.
`git@github.com:<owner>/court-bench-study.git`) and put a deploy key with write access
to that repository into the secret `STUDY_REPO_DEPLOY_KEY`. Without a URL, the page offers
protocol and results as ZIP files to commit by hand. A GitHub release from each tag
(created by hand) triggers the Zenodo archive and DOI.

## Development

```bash
uv sync
BENCH_DATA_DIR=dev-data BENCH_CONFIG=config/providers.yaml BENCH_SECRETS_DIR=dev-secrets \
  BENCH_DEV_LOGIN=1 BENCH_ADMIN_EMAILS=you@example.org uv run bench serve
uv run bench worker                     # same env as serve; runs the orders' LLM calls
uv run bench ris-mcp --port 8001        # condition C; worker: BENCH_RIS_MCP_URL=http://localhost:8001/mcp
uv run bench check-providers            # test call to every model with a key
uv run bench import-cases --from 2025-07-01   # same as the import on the cases page
uv run bench export results.zip         # data, metrics and dashboard (as on the dashboard)
uv run pytest && uv run ruff check && uv run mypy src tests
pre-commit install --hook-type pre-commit --hook-type commit-msg
```

