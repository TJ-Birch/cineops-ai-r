from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from cineops.database import AuditEvent, Base, ProductionRequirement
from cineops.extraction import RuleBasedProvider, analyze_screenplay
from cineops.seed import seed_demo
from cineops.workspace import production_health, project_scenes


def prepared_workspace() -> tuple[Session, int, ProductionRequirement]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    project = seed_demo(session)
    screenplay = project.screenplay_versions[0]
    screenplay.extracted_text = "INT. RESTAURANT - NIGHT\nMAYA carries a red umbrella."
    session.commit()
    scene = analyze_screenplay(session, screenplay, RuleBasedProvider())[0]
    return session, project.id, scene.requirements[0]


def test_workspace_filters_and_health() -> None:
    session, project_id, _ = prepared_workspace()
    assert len(project_scenes(session, project_id, location="RESTAURANT")) == 1
    assert project_scenes(session, project_id, time_of_day="DAY") == []
    assert len(project_scenes(session, project_id, query="rest")) == 1
    health = production_health(session, project_id)
    assert health.scene_count == 1
    assert health.unresolved_requirements == 1
    assert health.average_complexity > 0


def test_edit_audit_shape_preserves_evidence() -> None:
    session, project_id, requirement = prepared_workspace()
    evidence = requirement.source_excerpt
    requirement.description = "Hero umbrella"
    session.add(
        AuditEvent(
            project_id=project_id,
            action="requirement.edited",
            entity_type="production_requirement",
            entity_id=requirement.id,
            before={"description": "Umbrella"},
            after={"description": "Hero umbrella"},
        )
    )
    session.commit()
    assert requirement.source_excerpt == evidence
    assert session.scalar(select(AuditEvent)) is not None
