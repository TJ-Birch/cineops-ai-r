from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from itertools import permutations

from sqlalchemy.orm import Session

from cineops.database import Project, Scene, ScheduleOption


@dataclass(frozen=True)
class SceneConstraint:
    scene_id: int
    available_dates: tuple[date, ...]
    location: str
    estimated_cost_cents: int = 100_000
    risk_score: float = 0.2
    locked_date: date | None = None


@dataclass(frozen=True)
class ScheduleAssignment:
    scene_id: int
    shoot_date: str
    location: str


@dataclass(frozen=True)
class ScheduleResult:
    name: str
    assignments: list[ScheduleAssignment]
    score: float
    duration_days: int
    estimated_cost_cents: int
    risk_score: float
    tradeoffs: list[str]


class SchedulingError(ValueError):
    pass


def optimize_schedule(
    session: Session,
    project_id: int,
    constraints: list[SceneConstraint],
    option_count: int = 2,
) -> list[ScheduleOption]:
    if session.get(Project, project_id) is None:
        raise SchedulingError("Project does not exist")
    if not constraints:
        raise SchedulingError("At least one scene is required")
    for constraint in constraints:
        scene = session.get(Scene, constraint.scene_id)
        if scene is None or scene.screenplay.project_id != project_id:
            raise SchedulingError(f"Scene {constraint.scene_id} does not belong to project")
        if constraint.locked_date and constraint.locked_date not in constraint.available_dates:
            raise SchedulingError(
                f"Scene {constraint.scene_id} is locked to an unavailable date "
                f"{constraint.locked_date}"
            )
        if not constraint.available_dates:
            raise SchedulingError(f"Scene {constraint.scene_id} has no available dates")
    candidates: list[ScheduleResult] = []
    orders = list(permutations(constraints))[: max(option_count * 4, 8)]
    for index, order in enumerate(orders):
        used: set[date] = set()
        assignments: list[ScheduleAssignment] = []
        feasible = True
        for constraint in order:
            chosen = constraint.locked_date
            if chosen is None:
                chosen = next(
                    (day for day in sorted(constraint.available_dates) if day not in used), None
                )
            if chosen is None or chosen in used:
                feasible = False
                break
            used.add(chosen)
            assignments.append(
                ScheduleAssignment(constraint.scene_id, chosen.isoformat(), constraint.location)
            )
        if not feasible:
            continue
        assignments.sort(key=lambda item: item.shoot_date)
        dates = [date.fromisoformat(item.shoot_date) for item in assignments]
        location_moves = sum(
            left.location != right.location
            for left, right in zip(assignments, assignments[1:], strict=False)
        )
        base_cost = sum(item.estimated_cost_cents for item in constraints)
        move_cost = location_moves * 50_000
        risk = round(sum(item.risk_score for item in constraints) / len(constraints), 3)
        duration = (max(dates) - min(dates)).days + 1
        score = round(duration * 10 + (base_cost + move_cost) / 100_000 + risk * 100, 2)
        candidates.append(
            ScheduleResult(
                name=f"Option {index + 1}",
                assignments=assignments,
                score=score,
                duration_days=duration,
                estimated_cost_cents=base_cost + move_cost,
                risk_score=risk,
                tradeoffs=[
                    f"{location_moves} location moves",
                    f"{duration} calendar days",
                    "Locked dates preserved",
                ],
            )
        )
    unique: dict[tuple[tuple[int, str], ...], ScheduleResult] = {}
    for candidate in sorted(candidates, key=lambda item: item.score):
        key = tuple((item.scene_id, item.shoot_date) for item in candidate.assignments)
        unique.setdefault(key, candidate)
    selected = list(unique.values())[:option_count]
    if not selected:
        raise SchedulingError("No feasible schedule: available dates and locks conflict")
    stored: list[ScheduleOption] = []
    for candidate in selected:
        option = ScheduleOption(
            project_id=project_id,
            name=candidate.name,
            assignments=[asdict(item) for item in candidate.assignments],
            score=candidate.score,
            duration_days=candidate.duration_days,
            estimated_cost_cents=candidate.estimated_cost_cents,
            risk_score=candidate.risk_score,
            explanation=candidate.tradeoffs,
        )
        session.add(option)
        stored.append(option)
    session.commit()
    return stored
