from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base, Scene
from cineops.scheduling import SceneConstraint, SchedulingError, optimize_schedule
from cineops.seed import seed_demo


def setup_scenes() -> tuple[Session, int, list[Scene]]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    project = seed_demo(session)
    screenplay = project.screenplay_versions[0]
    screenplay.scenes.append(
        Scene(
            scene_number="2",
            heading="EXT. ROOFTOP - NIGHT",
            location="Rooftop",
            interior_exterior="EXT",
            time_of_day="NIGHT",
            complexity_score=0.8,
        )
    )
    screenplay.scenes.append(
        Scene(
            scene_number="3",
            heading="INT. STUDIO - DAY",
            location="Studio",
            interior_exterior="INT",
            time_of_day="DAY",
            complexity_score=0.3,
        )
    )
    session.commit()
    return session, project.id, screenplay.scenes


def test_scheduler_returns_comparable_feasible_options_and_preserves_locks() -> None:
    session, project_id, scenes = setup_scenes()
    days = (date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3))
    constraints = [
        SceneConstraint(scenes[0].id, days, "Restaurant", locked_date=days[0]),
        SceneConstraint(scenes[1].id, days, "Rooftop", risk_score=0.8),
        SceneConstraint(scenes[2].id, days, "Studio"),
    ]
    options = optimize_schedule(session, project_id, constraints, option_count=2)
    assert len(options) == 2
    assert all(len(option.assignments) == 3 for option in options)
    assert all(len({item["shoot_date"] for item in option.assignments}) == 3 for option in options)
    assert all(
        next(item for item in option.assignments if item["scene_id"] == scenes[0].id)["shoot_date"]
        == "2026-09-01"
        for option in options
    )
    assert options[0].explanation and options[0].score > 0


def test_scheduler_explains_impossible_hard_constraint() -> None:
    session, project_id, scenes = setup_scenes()
    with pytest.raises(SchedulingError, match="locked to an unavailable date"):
        optimize_schedule(
            session,
            project_id,
            [
                SceneConstraint(
                    scenes[0].id,
                    (date(2026, 9, 1),),
                    "Restaurant",
                    locked_date=date(2026, 9, 2),
                )
            ],
        )
