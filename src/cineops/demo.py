from pathlib import Path
from typing import TypedDict

from sqlalchemy import select
from sqlalchemy.orm import Session

from cineops.database import Project, Scene, ScreenplayVersion
from cineops.extraction import RuleBasedProvider, analyze_screenplay
from cineops.impact import Impact, analyze_change
from cineops.seed import seed_demo


class DemoContext(TypedDict):
    project: Project
    screenplay: ScreenplayVersion
    scenes: list[Scene]
    first_scene: Scene


class DemoImpact(TypedDict):
    proposal_id: int
    impacts: list[Impact]
    recommendation_ids: list[int]


def prepare_demo(session: Session) -> DemoContext:
    project = seed_demo(session)
    screenplay = project.screenplay_versions[0]
    sample_path = Path(__file__).parents[2] / "samples" / "midnight-on-the-rooftop.txt"
    screenplay.extracted_text = sample_path.read_text()
    screenplay.filename = sample_path.name
    session.commit()
    scenes = analyze_screenplay(session, screenplay, RuleBasedProvider())
    first = scenes[0]
    return {
        "project": project,
        "screenplay": screenplay,
        "scenes": scenes,
        "first_scene": first,
    }


def reset_demo(session: Session) -> DemoContext:
    existing = session.scalar(select(Project).where(Project.name == "Midnight on the Rooftop"))
    if existing is not None:
        session.delete(existing)
        session.commit()
    return prepare_demo(session)


def demo_impact(session: Session, scene_id: int) -> DemoImpact:
    report = analyze_change(
        session,
        scene_id,
        "Move the restaurant scene to an outdoor rooftop at night",
        {"location": "City Rooftop", "interior_exterior": "EXT", "time_of_day": "NIGHT"},
    )
    return {
        "proposal_id": report.proposal_id,
        "impacts": report.impacts,
        "recommendation_ids": report.recommendation_ids,
    }
