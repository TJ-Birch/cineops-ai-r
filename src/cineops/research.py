from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from cineops.database import Project, ResearchReport, Scene


@dataclass(frozen=True)
class Citation:
    title: str
    url: str
    retrieved_at: str


@dataclass(frozen=True)
class Finding:
    claim: str
    kind: str
    citations: list[Citation]
    cost_signal: str | None = None
    schedule_signal: str | None = None
    risk_signal: str | None = None


class ResearchProvider(Protocol):
    name: str

    def research(self, question: str, context: dict[str, object]) -> list[Finding]: ...


class ResearchError(RuntimeError):
    pass


@dataclass
class DemoResearchProvider:
    name: str = "demo"

    def research(self, question: str, context: dict[str, object]) -> list[Finding]:
        now = datetime.now(timezone.utc).isoformat()
        location = str(context.get("location", "the proposed location"))
        return [
            Finding(
                claim=(
                    f"Confirm filming permits and access rules for {location} "
                    "with the local authority."
                ),
                kind="fact",
                citations=[Citation("Local film office", "https://example.com/film-office", now)],
                schedule_signal="Allow lead time for permit review",
                risk_signal="Permit requirements can change",
            ),
            Finding(
                claim="A nearby controlled interior may reduce weather and sound exposure.",
                kind="inference",
                citations=[
                    Citation("Production services directory", "https://example.com/locations", now)
                ],
                cost_signal="Compare stage rental with weather-contingency cost",
            ),
        ]


def run_research(
    session: Session,
    project_id: int,
    question: str,
    provider: ResearchProvider,
    scene_id: int | None = None,
    cache_seconds: int = 3600,
    refresh: bool = False,
) -> tuple[ResearchReport, bool]:
    project = session.get(Project, project_id)
    if project is None:
        raise ResearchError("Project does not exist")
    scene = session.get(Scene, scene_id) if scene_id is not None else None
    if scene_id is not None and (scene is None or scene.screenplay.project_id != project_id):
        raise ResearchError("Scene does not belong to project")
    digest = sha256(f"{project_id}:{scene_id}:{question.strip().lower()}".encode()).hexdigest()
    now = datetime.now(timezone.utc)
    cached = session.scalar(
        select(ResearchReport)
        .where(ResearchReport.query_hash == digest, ResearchReport.status == "complete")
        .order_by(ResearchReport.retrieved_at.desc())
    )
    if cached is not None and not refresh:
        expires = cached.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires > now:
            return cached, True
    context: dict[str, object] = {"project": project.name}
    if scene is not None:
        context.update(
            {"scene_id": scene.id, "location": scene.location, "time_of_day": scene.time_of_day}
        )
    try:
        findings = provider.research(question, context)
        if any(item.kind not in {"fact", "inference"} or not item.citations for item in findings):
            raise ResearchError(
                "Research findings must identify facts/inferences and include citations"
            )
        report = ResearchReport(
            project_id=project_id,
            scene_id=scene_id,
            question=question,
            query_hash=digest,
            provider=provider.name,
            findings=[
                {**asdict(item), "citations": [asdict(citation) for citation in item.citations]}
                for item in findings
            ],
            retrieved_at=now,
            expires_at=now + timedelta(seconds=cache_seconds),
        )
    except Exception as error:
        report = ResearchReport(
            project_id=project_id,
            scene_id=scene_id,
            question=question,
            query_hash=digest,
            provider=provider.name,
            status="failed",
            error=str(error),
            findings=[],
            retrieved_at=now,
            expires_at=now,
        )
    session.add(report)
    session.commit()
    session.refresh(report)
    return report, False
