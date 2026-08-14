# CineOps AI

AI production intelligence for filmmakers: screenplay breakdown, external research, and explainable change-impact analysis.

## Quick start

Prerequisite: [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
make setup
make migrate
make seed
make dev
```

Open <http://127.0.0.1:8000>. API documentation is available at <http://127.0.0.1:8000/docs>.

The guided demo is available at <http://127.0.0.1:8000/demo> and uses an original sample screenplay from `samples/`.

Health checks:

```bash
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:8000/api/health/database
```

The default configuration uses SQLite and inline background jobs, so local development does not require containers. Copy `.env.example`; never commit `.env` or provider credentials.

## Quality checks

```bash
make check
```

This runs Ruff linting, strict mypy type checking, and the pytest suite. The same checks run in GitHub Actions for pull requests and pushes to `main`.

## Production-like services

The Compose topology includes the API, PostgreSQL, and Redis:

```bash
cp .env.example .env
docker compose up --build
```

Docker is optional for the local quick start. The API's PostgreSQL driver and Redis worker implementation will be added with the features that use them; the current default is intentionally self-contained.

## Project structure and decisions

See [docs/architecture.md](docs/architecture.md) for the initial stack, boundaries, and repository layout.

Operational documentation: [security](docs/security.md), [observability](docs/observability.md), [quality budgets](docs/quality-budgets.md), and [demo/deployment runbook](docs/demo-runbook.md).

## Responsible AI boundaries

AI-derived analysis is a reviewable proposal, not the production system of record. CineOps AI can miss requirements or estimate impacts incorrectly. Producers remain responsible for budgets, permits, safety, labor rules, schedules, and final decisions. Never upload confidential material to an environment whose storage and provider-retention policies have not been approved.

Public demo: _deploy `render.yaml` and add the URL here_. Demo video: _add a YouTube or Vimeo URL here_.

## Commands

- `make setup` — create/update the virtual environment
- `make dev` — run the application
- `make migrate` — apply idempotent database migrations
- `make seed` — load idempotent demonstration data
- `make lint` — run static lint checks
- `make format` — format source files
- `make typecheck` — run strict type checking
- `make test` — run tests with coverage
- `make eval` — run offline AI quality evaluation gates
- `make check` — run the full local CI suite
