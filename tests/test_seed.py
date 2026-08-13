import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import cineops.seed as seed_module
from cineops.database import Base, Project


def test_project_model_round_trip() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Project(name="Test Production"))
        session.commit()
        project = session.scalar(select(Project).where(Project.name == "Test Production"))
    assert project is not None
    assert project.status == "planning"


def test_seed_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(seed_module, "SessionLocal", factory)
    monkeypatch.setattr(seed_module, "initialize_database", lambda: None)

    seed_module.seed()
    seed_module.seed()

    with Session(engine) as session:
        projects = session.scalars(select(Project)).all()
    assert [project.name for project in projects] == ["Midnight on the Rooftop"]
