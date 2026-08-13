import pytest
from httpx import ASGITransport, AsyncClient

from cineops.database import initialize_database
from cineops.main import app


@pytest.fixture(autouse=True)
def initialize_test_database() -> None:
    initialize_database()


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
