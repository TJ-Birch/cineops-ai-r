from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base
from cineops.demo import demo_impact, prepare_demo


def test_demo_completes_core_workflow_with_original_fixture() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        context = prepare_demo(session)
        assert len(context["scenes"]) == 2
        first = context["first_scene"]
        impact = demo_impact(session, first.id)
        departments = {item.department for item in impact["impacts"]}
        assert {"location", "weather", "lighting", "safety"} <= departments
