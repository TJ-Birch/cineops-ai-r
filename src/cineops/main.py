from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from cineops.config import get_settings
from cineops.database import check_database, get_session, initialize_database
from cineops.extraction import ExtractionError, RuleBasedProvider, analyze_screenplay
from cineops.screenplays import ScreenplayUploadError, store_screenplay

PACKAGE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    yield


app = FastAPI(title="CineOps AI", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/api/health")
async def api_health() -> dict[str, str]:
    return {"status": "ok", "service": "api", "environment": get_settings().app_env}


@app.get("/api/health/database")
async def database_health(session: Annotated[Session, Depends(get_session)]) -> dict[str, Any]:
    return {"status": "ok" if check_database(session) else "error", "service": "database"}


@app.post("/api/projects/{project_id}/screenplays", status_code=201)
async def upload_screenplay(
    project_id: int,
    session: Annotated[Session, Depends(get_session)],
    screenplay: Annotated[UploadFile, File()],
) -> dict[str, Any]:
    settings = get_settings()
    content = await screenplay.read(settings.max_upload_bytes + 1)
    try:
        version, duplicate = store_screenplay(
            session=session,
            project_id=project_id,
            filename=screenplay.filename or "screenplay",
            content_type=screenplay.content_type or "application/octet-stream",
            content=content,
            upload_dir=Path(settings.upload_dir),
            max_bytes=settings.max_upload_bytes,
        )
    except ScreenplayUploadError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "id": version.id,
        "version": version.version_number,
        "status": version.processing_status,
        "duplicate": duplicate,
    }


@app.get("/api/screenplays/{screenplay_id}")
async def screenplay_status(
    screenplay_id: int, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    from cineops.database import ScreenplayVersion

    screenplay = session.get(ScreenplayVersion, screenplay_id)
    if screenplay is None:
        raise HTTPException(status_code=404, detail="Screenplay not found")
    return {
        "id": screenplay.id,
        "version": screenplay.version_number,
        "filename": screenplay.filename,
        "status": screenplay.processing_status,
        "error": screenplay.processing_error,
    }


@app.post("/api/screenplays/{screenplay_id}/analyze")
async def analyze_uploaded_screenplay(
    screenplay_id: int, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    from cineops.database import ScreenplayVersion

    screenplay = session.get(ScreenplayVersion, screenplay_id)
    if screenplay is None:
        raise HTTPException(status_code=404, detail="Screenplay not found")
    try:
        scenes = analyze_screenplay(session, screenplay, RuleBasedProvider())
    except ExtractionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"screenplay_id": screenplay.id, "scene_count": len(scenes), "status": "complete"}


@app.patch("/api/requirements/{requirement_id}/review")
async def review_requirement(
    requirement_id: int,
    status: str,
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, Any]:
    from cineops.database import ProductionRequirement, ReviewStatus, utc_now

    if status not in {item.value for item in ReviewStatus}:
        raise HTTPException(status_code=422, detail="Invalid review status")
    requirement = session.get(ProductionRequirement, requirement_id)
    if requirement is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    requirement.review_status = status
    requirement.reviewed_at = utc_now()
    session.commit()
    return {"id": requirement.id, "status": requirement.review_status}
