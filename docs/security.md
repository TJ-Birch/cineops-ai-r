# Security and privacy model

## Assets and trust boundaries

Screenplays, production plans, budgets, availability, research, and recommendations are confidential production data. Untrusted inputs cross boundaries at uploads, AI/provider responses, external research, HTTP requests, logs, and exported telemetry.

## Controls

- Passwords use salted PBKDF2-SHA256 with 310,000 iterations; plaintext passwords are never stored.
- API access uses short-lived HMAC-signed bearer tokens. Production must set a high-entropy `AUTH_SECRET` outside source control.
- Every project-scoped API request is mapped back to its project and checked against owner/editor/viewer membership on the server.
- Viewers are read-only. Editors may modify production records. Owners additionally administer membership.
- Files are stored under random private keys, never served by the static web mount. Downloads require a short-lived grant bound to both user and storage key.
- Human edits and recommendation decisions create or preserve auditable state. Data export/deletion must retain a tombstoned audit record where required by policy.
- Screenplay text, passwords, bearer tokens, provider keys, and personal data must be redacted from logs, traces, metrics, and error reports.

## Threats and mitigations

| Threat | Mitigation |
| --- | --- |
| Malicious screenplay instructions | Treat documents as data, use structured schemas, constrain provider tools, and require human approval. |
| Cross-project access | Central resource-to-project authorization plus role checks. |
| Path traversal or executable upload | Server-generated storage keys, MIME/size validation, no public file serving. |
| Forged or replayed links | HMAC signatures, short expiry, file-bound grants, TLS in production. |
| AI/provider data leakage | Minimize context, use approved providers, redact telemetry, document retention. |
| Research misinformation | Preserve citations and retrieval dates; separate facts from inference. |
| Secret leakage | Environment-only secrets, `.env` ignored, CI secret scanning recommended. |

## Retention, export, and deletion

Production deployments must define retention per project. Owners may request an export of deterministic records, provenance, and audit history. Deletion removes private files and project-scoped records after a confirmation window; security/audit tombstones retain only the minimum legally required metadata.

