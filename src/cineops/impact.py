from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.orm import Session

from cineops.database import ProposedChange, Recommendation, Risk, Scene, utc_now


@dataclass(frozen=True)
class Impact:
    department: str
    cause: str
    effect: str
    severity: str
    confidence: float
    evidence: dict[str, object]
    estimated_cost_cents: int | None = None
    estimated_delay_hours: int | None = None


@dataclass(frozen=True)
class ImpactReport:
    proposal_id: int
    impacts: list[Impact]
    recommendation_ids: list[int]


class ImpactAnalysisError(ValueError):
    pass


def analyze_change(
    session: Session, scene_id: int, description: str, changes: dict[str, object]
) -> ImpactReport:
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise ImpactAnalysisError("Scene does not exist")
    proposal = ProposedChange(
        project_id=scene.screenplay.project_id,
        scene_id=scene.id,
        description=description,
        changes=changes,
    )
    session.add(proposal)
    session.flush()
    impacts = _derive_impacts(scene, changes)
    recommendations: list[Recommendation] = []
    for impact in impacts:
        risk = Risk(
            project_id=proposal.project_id,
            scene_id=scene.id,
            category=impact.department,
            title=impact.effect,
            description=impact.cause,
            severity=impact.severity,
            confidence=impact.confidence,
            estimated_exposure_cents=impact.estimated_cost_cents,
            evidence=impact.evidence,
        )
        session.add(risk)
        session.flush()
        recommendation = Recommendation(
            project_id=proposal.project_id,
            risk_id=risk.id,
            title=f"Mitigate {impact.department} impact",
            rationale=impact.effect,
            proposed_changes={"proposal_id": proposal.id, "department": impact.department},
        )
        session.add(recommendation)
        recommendations.append(recommendation)
    session.commit()
    return ImpactReport(proposal.id, impacts, [item.id for item in recommendations])


def _derive_impacts(scene: Scene, changes: dict[str, object]) -> list[Impact]:
    impacts: list[Impact] = []
    new_location = str(changes.get("location", ""))
    new_time = str(changes.get("time_of_day", ""))
    outdoors = "rooftop" in new_location.lower() or str(changes.get("interior_exterior")) == "EXT"
    evidence = {"scene_id": scene.id, "before": scene.heading, "proposed": changes}
    if new_location and new_location.lower() != scene.location.lower():
        impacts.extend(
            [
                Impact(
                    "location",
                    "Location changes",
                    "Location agreement and permit review required",
                    "high",
                    0.95,
                    evidence,
                    150000,
                ),
                Impact(
                    "transportation",
                    "Unit moves to a new location",
                    "Crew and equipment transport plan changes",
                    "medium",
                    0.82,
                    evidence,
                    75000,
                    3,
                ),
                Impact(
                    "continuity",
                    "Physical set changes",
                    "Art and continuity references must be re-approved",
                    "medium",
                    0.88,
                    evidence,
                ),
            ]
        )
    if outdoors:
        impacts.extend(
            [
                Impact(
                    "weather",
                    "Exterior rooftop exposure",
                    "Weather can delay or cancel the shoot",
                    "high",
                    0.93,
                    evidence,
                    None,
                    6,
                ),
                Impact(
                    "sound",
                    "Exterior city environment",
                    "Traffic and wind noise require mitigation",
                    "medium",
                    0.86,
                    evidence,
                    50000,
                ),
                Impact(
                    "safety",
                    "Work at height",
                    "Fall protection and safety supervision required",
                    "critical",
                    0.98,
                    evidence,
                    100000,
                ),
            ]
        )
    if new_time.upper() == "NIGHT" and scene.time_of_day.upper() != "NIGHT":
        impacts.extend(
            [
                Impact(
                    "lighting",
                    "Shoot moves to night",
                    "Additional lighting package and power required",
                    "high",
                    0.96,
                    evidence,
                    200000,
                    2,
                ),
                Impact(
                    "crew",
                    "Night work",
                    "Crew turnaround and overtime must be recalculated",
                    "high",
                    0.9,
                    evidence,
                    180000,
                    4,
                ),
                Impact(
                    "schedule",
                    "Night-only shooting window",
                    "Available shooting hours become constrained",
                    "high",
                    0.91,
                    evidence,
                    None,
                    8,
                ),
            ]
        )
    if not impacts:
        impacts.append(
            Impact(
                "production",
                "Creative change proposed",
                "Department review required",
                "low",
                0.65,
                evidence,
            )
        )
    return impacts


def decide_recommendation(
    session: Session, recommendation_id: int, decision: str
) -> Recommendation:
    if decision not in {"accepted", "rejected", "action_item"}:
        raise ImpactAnalysisError("Invalid recommendation decision")
    recommendation = session.get(Recommendation, recommendation_id)
    if recommendation is None:
        raise ImpactAnalysisError("Recommendation does not exist")
    recommendation.status = decision
    if decision == "accepted":
        recommendation.approved_at = utc_now()
    session.commit()
    return recommendation


def apply_proposal(session: Session, proposal_id: int) -> ProposedChange:
    proposal = session.get(ProposedChange, proposal_id)
    if proposal is None:
        raise ImpactAnalysisError("Proposal does not exist")
    scene = session.get(Scene, proposal.scene_id)
    if scene is None:
        raise ImpactAnalysisError("Scene does not exist")
    for field in ("location", "time_of_day", "interior_exterior"):
        value = proposal.changes.get(field)
        if isinstance(value, str):
            setattr(scene, field, value)
    proposal.status = "applied"
    proposal.applied_at = utc_now()
    session.commit()
    return proposal
