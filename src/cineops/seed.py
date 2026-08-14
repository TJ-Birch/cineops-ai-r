from sqlalchemy import select
from sqlalchemy.orm import Session

from cineops.database import (
    ProductionRequirement,
    Project,
    Scene,
    ScreenplayVersion,
    SessionLocal,
    initialize_database,
)


def seed_demo(session: Session) -> Project:
    existing = session.scalar(select(Project).where(Project.name == "Midnight on the Rooftop"))
    if existing is not None:
        return existing
    project = Project(name="Midnight on the Rooftop", status="pre-production", budget_cents=5000000)
    screenplay = ScreenplayVersion(
        version_number=1,
        filename="midnight-on-the-rooftop.txt",
        content_type="text/plain",
        storage_key="demo/midnight-on-the-rooftop-v1.txt",
        content_sha256="demo",
        extracted_text="INT. RESTAURANT - NIGHT\nMAYA enters carrying a red umbrella.",
        processing_status="complete",
    )
    scene = Scene(
        scene_number="1",
        heading="INT. RESTAURANT - NIGHT",
        location="Restaurant",
        interior_exterior="INT",
        time_of_day="NIGHT",
        source_page=1,
        source_start_line=1,
        source_end_line=2,
        complexity_score=0.25,
    )
    scene.requirements.append(
        ProductionRequirement(
            department="art",
            category="prop",
            description="Red umbrella",
            source_excerpt="carrying a red umbrella",
            source_page=1,
            provider="demo",
            model_version="fixture-v1",
            prompt_version="extraction-v1",
            confidence=1.0,
            review_status="approved",
        )
    )
    screenplay.scenes.append(scene)
    project.screenplay_versions.append(screenplay)
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


def seed() -> None:
    initialize_database()
    with SessionLocal() as session:
        seed_demo(session)


if __name__ == "__main__":
    seed()
