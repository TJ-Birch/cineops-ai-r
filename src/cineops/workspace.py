from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from cineops.database import ProductionRequirement, Project, Risk, Scene, ScreenplayVersion


@dataclass(frozen=True)
class ProductionHealth:
    scene_count: int
    unresolved_requirements: int
    high_risks: int
    average_complexity: float


def project_scenes(
    session: Session,
    project_id: int,
    query: str = "",
    location: str = "",
    time_of_day: str = "",
    minimum_complexity: float = 0,
) -> list[Scene]:
    statement = (
        select(Scene)
        .join(ScreenplayVersion)
        .where(ScreenplayVersion.project_id == project_id)
        .options(selectinload(Scene.requirements))
        .order_by(Scene.scene_number)
    )
    if query:
        term = f"%{query}%"
        statement = statement.where(or_(Scene.heading.ilike(term), Scene.location.ilike(term)))
    if location:
        statement = statement.where(Scene.location == location)
    if time_of_day:
        statement = statement.where(Scene.time_of_day == time_of_day)
    if minimum_complexity:
        statement = statement.where(Scene.complexity_score >= minimum_complexity)
    return list(session.scalars(statement).unique())


def production_health(session: Session, project_id: int) -> ProductionHealth:
    scene_filter = Scene.screenplay_id.in_(
        select(ScreenplayVersion.id).where(ScreenplayVersion.project_id == project_id)
    )
    scene_count = session.scalar(select(func.count(Scene.id)).where(scene_filter)) or 0
    unresolved = (
        session.scalar(
            select(func.count(ProductionRequirement.id)).where(
                ProductionRequirement.scene_id.in_(select(Scene.id).where(scene_filter)),
                ProductionRequirement.review_status == "pending",
            )
        )
        or 0
    )
    high_risks = (
        session.scalar(
            select(func.count(Risk.id)).where(
                Risk.project_id == project_id, Risk.severity.in_(["high", "critical"])
            )
        )
        or 0
    )
    average = session.scalar(select(func.avg(Scene.complexity_score)).where(scene_filter)) or 0
    return ProductionHealth(scene_count, unresolved, high_risks, round(float(average), 2))


def get_project(session: Session, project_id: int) -> Project | None:
    return session.get(Project, project_id)
