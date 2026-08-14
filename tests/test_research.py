from dataclasses import dataclass

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base
from cineops.research import Citation, Finding, run_research
from cineops.seed import seed_demo


@dataclass
class FakeProvider:
    name: str = "fake"
    calls: int = 0

    def research(self, question: str, context: dict[str, object]) -> list[Finding]:
        self.calls += 1
        return [
            Finding(
                claim=f"A permit is required near {context['location']}",
                kind="fact",
                citations=[
                    Citation("Film office", "https://film.example/permit", "2026-08-13T00:00:00Z")
                ],
                cost_signal="Permit fee",
                schedule_signal="Five-day review",
                risk_signal="Approval is not guaranteed",
            ),
            Finding(
                claim="A studio alternative may lower weather risk",
                kind="inference",
                citations=[Citation("Studio", "https://studio.example", "2026-08-13T00:00:00Z")],
            ),
        ]


def setup_research() -> tuple[Session, int, int]:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    project = seed_demo(session)
    return session, project.id, project.screenplay_versions[0].scenes[0].id


def test_research_is_cited_typed_and_cached() -> None:
    session, project_id, scene_id = setup_research()
    provider = FakeProvider()
    first, cached = run_research(session, project_id, "Find alternatives", provider, scene_id)
    second, cache_hit = run_research(session, project_id, "Find alternatives", provider, scene_id)
    assert cached is False
    assert cache_hit is True
    assert first.id == second.id
    assert provider.calls == 1
    assert {item["kind"] for item in first.findings} == {"fact", "inference"}
    assert first.findings[0]["citations"][0]["url"].startswith("https://")


def test_refresh_and_provider_failure_degrade_gracefully() -> None:
    session, project_id, scene_id = setup_research()
    provider = FakeProvider()
    run_research(session, project_id, "Vendors", provider, scene_id)
    refreshed, cached = run_research(
        session, project_id, "Vendors", provider, scene_id, refresh=True
    )
    assert cached is False
    assert provider.calls == 2
    assert refreshed.status == "complete"

    class BrokenProvider:
        name = "broken"

        def research(self, question: str, context: dict[str, object]) -> list[Finding]:
            raise TimeoutError("provider timeout")

    failed, _ = run_research(session, project_id, "Weather", BrokenProvider(), scene_id)
    assert failed.status == "failed"
    assert failed.findings == []
    assert "timeout" in (failed.error or "")
