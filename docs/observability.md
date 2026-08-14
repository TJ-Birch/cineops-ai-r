# Observability

Set `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318` in the API container to export OTLP traces and metrics. The local stack routes metrics through the OpenTelemetry Collector to Prometheus and provisions the CineOps Control Tower dashboard in Grafana.

Metric names use explicit units and bounded attributes only: operation, status, provider, risk level, and department. Project IDs, scene IDs, filenames, screenplay text, user identifiers, prompts, tokens, and provider keys are forbidden as labels. Logs apply a sensitive-data filter; spans record route templates and correlation IDs, never request bodies.

Technical signals include request/AI duration and AI failures. Production signals include risk counts, budget variance, and schedule delay. Starter alerts cover repeated AI failures and critical production risks.
