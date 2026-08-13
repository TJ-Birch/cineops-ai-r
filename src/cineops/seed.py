from sqlalchemy import select

from cineops.database import Project, SessionLocal, initialize_database


def seed() -> None:
    initialize_database()
    with SessionLocal() as session:
        existing = session.scalar(select(Project).where(Project.name == "Midnight on the Rooftop"))
        if existing is None:
            session.add(Project(name="Midnight on the Rooftop", status="pre-production"))
            session.commit()


if __name__ == "__main__":
    seed()

