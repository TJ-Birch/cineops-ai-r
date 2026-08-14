from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter, time
from typing import Annotated, Any

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from opentelemetry import trace
from pydantic import BaseModel
from sqlalchemy.orm import Session

from cineops.auth import (
    AuthError,
    authenticate_user,
    authorize_project,
    create_user,
    issue_token,
    project_for_resource,
    verify_token,
)
from cineops.config import get_settings
from cineops.database import SessionLocal, check_database, get_session, initialize_database
from cineops.demo import demo_impact, prepare_demo, reset_demo
from cineops.extraction import ExtractionError, RuleBasedProvider, analyze_screenplay
from cineops.impact import (
    ImpactAnalysisError,
    analyze_change,
    apply_proposal,
    decide_recommendation,
)
from cineops.observability import Telemetry, configure_observability, correlation_id
from cineops.research import DemoResearchProvider, ResearchError, run_research
from cineops.screenplays import ScreenplayUploadError, store_screenplay
from cineops.workspace import get_project, production_health, project_scenes

PACKAGE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    initialize_database()
    settings = get_settings()
    configure_observability(settings.otel_service_name, settings.otel_exporter_otlp_endpoint)
    yield


app = FastAPI(title="CineOps AI", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")
telemetry = Telemetry()
request_buckets: dict[str, tuple[int, int]] = {}


@app.middleware("http")
async def rate_limit(request: Request, call_next):  # type: ignore[no-untyped-def]
    if request.url.path.startswith("/api/"):
        minute = int(time() // 60)
        client = request.client.host if request.client else "unknown"
        bucket_minute, count = request_buckets.get(client, (minute, 0))
        count = count + 1 if bucket_minute == minute else 1
        request_buckets[client] = (minute, count)
        if count > get_settings().rate_limit_per_minute:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})
    return await call_next(request)


@app.middleware("http")
async def add_observability(request: Request, call_next):  # type: ignore[no-untyped-def]
    started = perf_counter()
    request_id = correlation_id(request.headers.get("x-correlation-id"))
    with trace.get_tracer("cineops.http").start_as_current_span("http.request") as span:
        span.set_attribute("http.request.method", request.method)
        span.set_attribute("url.path", request.url.path)
        span.set_attribute("cineops.correlation_id", request_id)
        response = await call_next(request)
    duration_ms = (perf_counter() - started) * 1000
    route = request.scope.get("route")
    operation = route.path if route else "unmatched"
    telemetry.record_request(duration_ms, str(operation), str(response.status_code))
    response.headers["X-Correlation-ID"] = request_id
    return response


class Credentials(BaseModel):
    email: str
    password: str
    display_name: str = ""


@app.middleware("http")
async def enforce_api_access(request: Request, call_next):  # type: ignore[no-untyped-def]
    path = request.url.path
    public = path in {
        "/api/health",
        "/api/health/database",
        "/api/auth/register",
        "/api/auth/login",
    }
    if not path.startswith("/api/") or public:
        return await call_next(request)
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        return JSONResponse(status_code=401, content={"detail": "Authentication required"})
    try:
        user_id = verify_token(authorization[7:], get_settings().auth_secret)
        parts = [part for part in path.split("/") if part]
        protected_resources = {
            "projects",
            "screenplays",
            "scenes",
            "requirements",
            "recommendations",
            "proposals",
            "research",
        }
        if len(parts) >= 3 and parts[1] in protected_resources:
            resource_id = int(parts[2])
            with SessionLocal() as session:
                project_id = project_for_resource(session, parts[1], resource_id)
                if project_id is not None:
                    permission = "read" if request.method == "GET" else "write"
                    authorize_project(session, user_id, project_id, permission)
        request.state.user_id = user_id
    except (AuthError, ValueError):
        return JSONResponse(status_code=403, content={"detail": "Project access denied"})
    return await call_next(request)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/demo", response_class=HTMLResponse)
async def demo(request: Request, session: Annotated[Session, Depends(get_session)]) -> HTMLResponse:
    context = prepare_demo(session)
    return templates.TemplateResponse(
        request=request, name="demo.html", context={**context, "impact": None}
    )


@app.post("/demo/impact", response_class=HTMLResponse)
async def run_demo_impact(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> HTMLResponse:
    context = prepare_demo(session)
    impact = demo_impact(session, context["first_scene"].id)
    return templates.TemplateResponse(
        request=request, name="demo.html", context={**context, "impact": impact}
    )


@app.post("/api/demo/reset")
async def reset_public_demo(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    if request.headers.get("x-demo-reset-token") != get_settings().demo_reset_token:
        raise HTTPException(status_code=403, detail="Invalid demo reset token")
    context = reset_demo(session)
    project = context["project"]
    return {"status": "reset", "project_id": project.id}


@app.get("/api/health")
async def api_health() -> dict[str, str]:
    return {"status": "ok", "service": "api", "environment": get_settings().app_env}


@app.get("/api/health/database")
async def database_health(session: Annotated[Session, Depends(get_session)]) -> dict[str, Any]:
    return {"status": "ok" if check_database(session) else "error", "service": "database"}


@app.post("/api/auth/register", status_code=201)
async def register(
    credentials: Credentials, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    try:
        user = create_user(
            session, credentials.email, credentials.display_name, credentials.password
        )
    except AuthError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"id": user.id, "email": user.email}


@app.post("/api/auth/login")
async def login(
    credentials: Credentials, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    try:
        user = authenticate_user(session, credentials.email, credentials.password)
    except AuthError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error
    settings = get_settings()
    return {
        "access_token": issue_token(user.id, settings.auth_secret, settings.auth_token_seconds),
        "token_type": "bearer",
        "expires_in": settings.auth_token_seconds,
    }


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


@app.get("/projects/{project_id}", response_class=HTMLResponse)
async def production_workspace(
    request: Request,
    project_id: int,
    session: Annotated[Session, Depends(get_session)],
    q: str = "",
    location: str = "",
    time_of_day: str = "",
    minimum_complexity: float = 0,
) -> HTMLResponse:
    project = get_project(session, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")
    scenes = project_scenes(session, project_id, q, location, time_of_day, minimum_complexity)
    return templates.TemplateResponse(
        request=request,
        name="workspace.html",
        context={
            "project": project,
            "scenes": scenes,
            "health": production_health(session, project_id),
            "filters": {"q": q, "location": location, "time_of_day": time_of_day},
        },
    )


@app.get("/api/projects/{project_id}/production-health")
async def project_health(
    project_id: int, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    if get_project(session, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    health = production_health(session, project_id)
    return {
        "scene_count": health.scene_count,
        "unresolved_requirements": health.unresolved_requirements,
        "high_risks": health.high_risks,
        "average_complexity": health.average_complexity,
    }


@app.patch("/api/requirements/{requirement_id}")
async def edit_requirement(
    requirement_id: int,
    description: str,
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, Any]:
    from cineops.database import AuditEvent, ProductionRequirement

    requirement = session.get(ProductionRequirement, requirement_id)
    if requirement is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    before = {"description": requirement.description}
    requirement.description = description.strip()
    project_id = requirement.scene.screenplay.project_id
    session.add(
        AuditEvent(
            project_id=project_id,
            action="requirement.edited",
            entity_type="production_requirement",
            entity_id=requirement.id,
            before=before,
            after={"description": requirement.description},
        )
    )
    session.commit()
    return {
        "id": requirement.id,
        "description": requirement.description,
        "source_excerpt": requirement.source_excerpt,
        "review_status": requirement.review_status,
    }


@app.post("/api/scenes/{scene_id}/impact-analysis")
async def create_impact_analysis(
    scene_id: int,
    description: str,
    changes: dict[str, object],
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, Any]:
    try:
        report = analyze_change(session, scene_id, description, changes)
    except ImpactAnalysisError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "proposal_id": report.proposal_id,
        "impacts": [impact.__dict__ for impact in report.impacts],
        "recommendation_ids": report.recommendation_ids,
        "plan_mutated": False,
    }


@app.patch("/api/recommendations/{recommendation_id}")
async def recommendation_decision(
    recommendation_id: int,
    decision: str,
    session: Annotated[Session, Depends(get_session)],
) -> dict[str, Any]:
    try:
        recommendation = decide_recommendation(session, recommendation_id, decision)
    except ImpactAnalysisError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"id": recommendation.id, "status": recommendation.status}


@app.post("/api/proposals/{proposal_id}/apply")
async def confirm_proposal(
    proposal_id: int, session: Annotated[Session, Depends(get_session)]
) -> dict[str, Any]:
    try:
        proposal = apply_proposal(session, proposal_id)
    except ImpactAnalysisError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"id": proposal.id, "status": proposal.status}


@app.post("/api/projects/{project_id}/research")
async def research_production_question(
    project_id: int,
    question: str,
    session: Annotated[Session, Depends(get_session)],
    scene_id: int | None = None,
    refresh: bool = False,
) -> dict[str, Any]:
    try:
        report, cached = run_research(
            session,
            project_id,
            question,
            DemoResearchProvider(),
            scene_id=scene_id,
            cache_seconds=get_settings().research_cache_seconds,
            refresh=refresh,
        )
    except ResearchError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "id": report.id,
        "status": report.status,
        "error": report.error,
        "findings": report.findings,
        "retrieved_at": report.retrieved_at,
        "expires_at": report.expires_at,
        "cached": cached,
    }
