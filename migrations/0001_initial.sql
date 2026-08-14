-- Canonical initial schema is defined by SQLAlchemy models in cineops.database.
-- Deploy with `python -m cineops.migrate`; this marker gives releases an immutable version.
CREATE TABLE IF NOT EXISTS schema_migrations (
  version VARCHAR(64) PRIMARY KEY,
  applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
INSERT INTO schema_migrations(version) VALUES ('0001_initial') ON CONFLICT DO NOTHING;

