import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base, ScreenplayVersion
from cineops.extraction import ExtractionError, RuleBasedProvider, analyze_screenplay
from cineops.seed import seed_demo


@pytest.fixture
def production() -> tuple[Session, ScreenplayVersion]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    project = seed_demo(session)
    screenplay = project.screenplay_versions[0]
    screenplay.extracted_text = (
        "INT. RESTAURANT - NIGHT\nMAYA carries a red umbrella.\n"
        "EXT. HIGHWAY - DAY\nA car crosses through a crowd."
    )
    session.commit()
    return session, screenplay


def test_extraction_is_structured_grounded_and_versioned(
    production: tuple[Session, ScreenplayVersion],
) -> None:
    session, screenplay = production
    scenes = analyze_screenplay(session, screenplay, RuleBasedProvider())
    assert [scene.location for scene in scenes] == ["RESTAURANT", "HIGHWAY"]
    umbrella = scenes[0].requirements[0]
    assert umbrella.source_excerpt == "MAYA carries a red umbrella."
    assert umbrella.provider == "local"
    assert umbrella.model_version == "rules-v1"
    assert umbrella.prompt_version == "extraction-v1"
    assert umbrella.review_status == "pending"
    assert 0 <= (umbrella.confidence or 0) <= 1


def test_reanalysis_replaces_scenes_without_duplication(
    production: tuple[Session, ScreenplayVersion],
) -> None:
    session, screenplay = production
    analyze_screenplay(session, screenplay, RuleBasedProvider())
    scenes = analyze_screenplay(session, screenplay, RuleBasedProvider())
    assert len(scenes) == 2


def test_invalid_provider_output_does_not_corrupt_existing_analysis(
    production: tuple[Session, ScreenplayVersion],
) -> None:
    session, screenplay = production
    original = analyze_screenplay(session, screenplay, RuleBasedProvider())

    class BrokenProvider:
        name = "broken"
        model_version = "broken"
        prompt_version = "broken"

        def extract(self, screenplay: str) -> dict[str, object]:
            return {"schema_version": "1.0", "scenes": [{"bad": "shape"}]}

    with pytest.raises(ExtractionError, match="invalid structured output"):
        analyze_screenplay(session, screenplay, BrokenProvider())
    assert session.get(type(original[0]), original[0].id) is not None


def test_empty_screenplay_is_rejected(production: tuple[Session, ScreenplayVersion]) -> None:
    session, screenplay = production
    screenplay.extracted_text = ""
    with pytest.raises(ExtractionError, match="no extracted text"):
        analyze_screenplay(session, screenplay, RuleBasedProvider())
