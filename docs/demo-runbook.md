# Demo and operations runbook

## Five-minute script

1. Open `/demo` and identify the original, redistributable sample screenplay.
2. Show the two-scene breakdown and evidence-linked requirements.
3. Explain that reviewed production facts remain deterministic.
4. Run **Analyze rooftop-at-night change**.
5. Highlight safety, weather, lighting, sound, crew, schedule, cost estimates, citations/provenance, and the explicit approval boundary.

## Deployment

`render.yaml` defines a Docker web service and managed PostgreSQL database. Configure provider keys only in the hosting secret store. Set a high-entropy authentication secret and demo-reset token. Start with strict provider quotas and budget alerts. Verify `/api/health`, `/api/health/database`, `/demo`, authentication, and the golden flow after deployment.

## Backup and rollback

- Schedule encrypted daily PostgreSQL backups with 30-day retention and test restoration monthly.
- Before schema changes, capture a provider snapshot and record the deployed Git commit.
- Roll back the application to the last healthy image, then restore the database only when a migration is not backward compatible.
- Private upload storage requires a separate versioned backup and lifecycle policy.

## Demo reset and incidents

`POST /api/demo/reset` requires both an authorized editor/owner token and `X-Demo-Reset-Token`. Rate limits protect API endpoints. On elevated AI failures, disable provider-backed calls, retain deterministic project access, and follow the observability alerts. Never copy screenplay text into incident tickets.

## Submission assets

After deployment, replace the README placeholders with the public demo URL and a YouTube/Vimeo walkthrough, then update the Devpost project links. Those are external release actions and are not performed by the repository build.

