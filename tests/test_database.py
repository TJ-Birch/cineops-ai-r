from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from cineops.database import Base, ProductionRequirement, Project, ReviewStatus
from cineops.seed import seed_demo


def test_seed_creates_complete_auditable_production() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        project = seed_demo(session)
        assert seed_demo(session).id == project.id
        screenplay = project.screenplay_versions[0]
        scene = screenplay.scenes[0]
        requirement = scene.requirements[0]
        assert screenplay.version_number == 1
        assert requirement.review_status == ReviewStatus.approved.value
        assert requirement.source_excerpt == "carrying a red umbrella"
        assert requirement.provider == "demo"
        assert session.scalars(select(Project)).all() == [project]


def test_project_supports_multiple_screenplay_versions() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        project = seed_demo(session)
        first = project.screenplay_versions[0]
        second = type(first)(
            version_number=2,
            filename="revision.txt",
            content_type="text/plain",
            storage_key="demo/revision.txt",
            content_sha256="revision",
        )
        project.screenplay_versions.append(second)
        session.commit()
        assert [version.version_number for version in project.screenplay_versions] == [1, 2]


def test_human_review_metadata_is_preserved() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seed_demo(session)
        requirement = session.scalar(select(ProductionRequirement))
        assert requirement is not None
        original_evidence = requirement.source_excerpt
        requirement.description = "Hero red umbrella"
        requirement.review_status = ReviewStatus.approved.value
        session.commit()
        assert requirement.source_excerpt == original_evidence
