from pathlib import Path

from sqlalchemy import text

from cineops.database import Base, engine


def migrate() -> None:
    Base.metadata.create_all(engine)
    migration = Path(__file__).parents[2] / "migrations" / "0001_initial.sql"
    if engine.dialect.name == "sqlite":
        statement = (
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version VARCHAR(64) PRIMARY KEY, "
            "applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        )
        with engine.begin() as connection:
            connection.execute(text(statement))
            connection.execute(
                text("INSERT OR IGNORE INTO schema_migrations(version) VALUES ('0001_initial')")
            )
    elif migration.exists():
        with engine.begin() as connection:
            for statement in migration.read_text().split(";"):
                if statement.strip():
                    connection.execute(text(statement))


if __name__ == "__main__":
    migrate()
