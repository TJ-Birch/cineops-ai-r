# Architecture

## Context

CineOps AI must combine probabilistic AI analysis with deterministic, auditable production data. The application therefore treats model output as a proposal with provenance and review state, never as the production system of record.

## Initial stack

- **Web:** server-rendered Jinja templates with progressive enhancement. This keeps the first deployable small and accessible; a separate SPA can be introduced when interaction complexity justifies it.
- **API:** FastAPI with typed HTTP contracts and generated OpenAPI documentation.
- **Persistence:** SQLAlchemy 2 with SQLite for zero-dependency local development and PostgreSQL in deployed environments.
- **Jobs:** a narrow asynchronous job-runner boundary. Development executes jobs inline; production will use Redis-backed workers when screenplay processing is implemented.
- **Operations:** Docker Compose describes the production-like API, PostgreSQL, and Redis topology. OpenTelemetry instrumentation is tracked separately.

## Repository layout

```text
src/cineops/        application, API, templates, and static assets
tests/              unit and application tests
docs/               architecture and engineering decisions
.github/workflows/  continuous integration
```

## Key decisions

1. Production facts and AI-derived suggestions use separate lifecycle metadata.
2. Every AI-derived fact must eventually retain evidence, provider/model version, confidence, and human review state.
3. Provider integrations live behind application interfaces so tests can use deterministic fakes.
4. Uploaded screenplay content and secrets must not be emitted to logs or telemetry.
5. SQLite is a developer convenience, not the deployment database.

