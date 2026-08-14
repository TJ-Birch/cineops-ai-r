from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from cineops.auth import create_user, issue_token
from cineops.config import get_settings
from cineops.database import (
    ProductionRequirement,
    Project,
    ProjectMembership,
    Scene,
    ScreenplayVersion,
    SessionLocal,
    initialize_database,
)
from cineops.main import app


@pytest.fixture(autouse=True)
def initialize_test_database() -> None:
    initialize_database()


@pytest.fixture
def api_identity() -> tuple[dict[str, str], int]:
    with SessionLocal() as session:
        user = create_user(
            session,
            f"api-{uuid4().hex}@example.com",
            "API User",
            "api-user-password-123",
        )
        token = issue_token(user.id, get_settings().auth_secret)
        return {"Authorization": f"Bearer {token}"}, user.id


@pytest.mark.anyio
async def test_frontend_is_available() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/")
    assert response.status_code == 200
    assert "Turn creative decisions" in response.text


@pytest.mark.anyio
async def test_api_health() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.anyio
async def test_database_health() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/health/database")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "database"}


@pytest.mark.anyio
async def test_application_lifespan() -> None:
    async with app.router.lifespan_context(app):
        pass


@pytest.mark.anyio
async def test_analyze_and_review_workflow(api_identity: tuple[dict[str, str], int]) -> None:
    headers, user_id = api_identity
    with SessionLocal() as session:
        project = Project(name="API extraction project")
        screenplay = ScreenplayVersion(
            version_number=1,
            filename="api.txt",
            content_type="text/plain",
            storage_key="tests/api.txt",
            content_sha256="api-extraction",
            extracted_text="INT. KITCHEN - NIGHT\nA red umbrella sits beside a car.",
            processing_status="complete",
        )
        project.screenplay_versions.append(screenplay)
        session.add(project)
        session.flush()
        session.add(ProjectMembership(project_id=project.id, user_id=user_id, role="editor"))
        session.commit()
        screenplay_id = screenplay.id

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers
    ) as client:
        analyzed = await client.post(f"/api/screenplays/{screenplay_id}/analyze")
        assert analyzed.json()["scene_count"] == 1
        with SessionLocal() as session:
            requirement = session.scalar(select(ProductionRequirement))
            assert requirement is not None
            requirement_id = requirement.id
        reviewed = await client.patch(
            f"/api/requirements/{requirement_id}/review", params={"status": "approved"}
        )
        assert reviewed.json()["status"] == "approved"


@pytest.mark.anyio
async def test_missing_analysis_resources_return_not_found(
    api_identity: tuple[dict[str, str], int],
) -> None:
    headers, _ = api_identity
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers
    ) as client:
        assert (await client.post("/api/screenplays/99999/analyze")).status_code == 404
        assert (
            await client.patch("/api/requirements/99999/review", params={"status": "approved"})
        ).status_code == 404


@pytest.mark.anyio
async def test_impact_analysis_requires_confirmation(
    api_identity: tuple[dict[str, str], int],
) -> None:
    headers, user_id = api_identity
    with SessionLocal() as session:
        project = Project(name="API impact project")
        screenplay = ScreenplayVersion(
            version_number=1,
            filename="impact.txt",
            content_type="text/plain",
            storage_key="tests/impact.txt",
            content_sha256="api-impact",
            extracted_text="INT. RESTAURANT - DAY\nAction",
            processing_status="complete",
        )
        scene = Scene(
            scene_number="1",
            heading="INT. RESTAURANT - DAY",
            location="Restaurant",
            interior_exterior="INT",
            time_of_day="DAY",
        )
        screenplay.scenes.append(scene)
        project.screenplay_versions.append(screenplay)
        session.add(project)
        session.flush()
        session.add(ProjectMembership(project_id=project.id, user_id=user_id, role="editor"))
        session.commit()
        scene_id = scene.id

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=headers
    ) as client:
        analyzed = await client.post(
            f"/api/scenes/{scene_id}/impact-analysis",
            params={"description": "Move to rooftop at night"},
            json={"location": "Rooftop", "interior_exterior": "EXT", "time_of_day": "NIGHT"},
        )
        payload = analyzed.json()
        assert payload["plan_mutated"] is False
        accepted = await client.patch(
            f"/api/recommendations/{payload['recommendation_ids'][0]}",
            params={"decision": "accepted"},
        )
        assert accepted.json()["status"] == "accepted"
        applied = await client.post(f"/api/proposals/{payload['proposal_id']}/apply")
        assert applied.json()["status"] == "applied"
