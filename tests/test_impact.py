from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base, Recommendation, Scene
from cineops.impact import analyze_change, apply_proposal, decide_recommendation
from cineops.seed import seed_demo


def setup_scene() -> tuple[Session, Scene]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    scene = seed_demo(session).screenplay_versions[0].scenes[0]
    scene.time_of_day = "DAY"
    session.commit()
    return session, scene


def test_rooftop_at_night_cross_department_golden_scenario() -> None:
    session, scene = setup_scene()
    original = (scene.location, scene.time_of_day)
    report = analyze_change(
        session,
        scene.id,
        "Move scene to an outdoor rooftop at night",
        {"location": "Rooftop", "interior_exterior": "EXT", "time_of_day": "NIGHT"},
    )
    departments = {impact.department for impact in report.impacts}
    assert {"location", "weather", "lighting", "sound", "crew", "schedule", "safety"} <= departments
    assert all(impact.cause and impact.evidence and impact.confidence for impact in report.impacts)
    assert any(impact.estimated_cost_cents for impact in report.impacts)
    assert any(impact.estimated_delay_hours for impact in report.impacts)
    session.refresh(scene)
    assert (scene.location, scene.time_of_day) == original


def test_proposal_requires_explicit_apply() -> None:
    session, scene = setup_scene()
    report = analyze_change(session, scene.id, "Move outside", {"location": "Rooftop"})
    apply_proposal(session, report.proposal_id)
    session.refresh(scene)
    assert scene.location == "Rooftop"


def test_recommendations_can_be_decided_or_actioned() -> None:
    session, scene = setup_scene()
    report = analyze_change(session, scene.id, "Move outside", {"location": "Rooftop"})
    recommendation = decide_recommendation(session, report.recommendation_ids[0], "accepted")
    assert recommendation.status == "accepted"
    assert recommendation.approved_at is not None
    second = session.get(Recommendation, report.recommendation_ids[1])
    assert second is not None
    assert decide_recommendation(session, second.id, "action_item").status == "action_item"
