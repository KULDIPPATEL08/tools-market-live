import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from backend.app.core.config import settings
from backend.app.init_db import init_database
from backend.app.api import (
    auth,
    sources,
    collection,
    records,
    research,
    gaps,
    opportunities,
    datasets,
    tools,
    analytics,
    automation,
    notifications,
    ai,
    export,
    search,
    startups,
    ai_radar,
    briefings,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("scoutboard")

production = settings.APP_ENV == "production"
app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="Unified Intelligence Discovery, Research, Data Collection, and AI-Assisted Analysis Platform",
    docs_url=None if production else f"{settings.API_V1_STR}/docs",
    openapi_url=None if production else f"{settings.API_V1_STR}/openapi.json",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.PUBLIC_ORIGIN] if production else settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event
@app.on_event("startup")
def on_startup():
    logger.info("Initializing Scoutboard database and services...")
    init_database()

# Healthcheck
@app.get("/api/health", tags=["System"])
def healthcheck():
    from sqlalchemy import text
    from backend.app.core.database import engine
    from fastapi import HTTPException
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable")
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "version": settings.VERSION,
        "database": "connected"
    }

import os
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, RedirectResponse

# Register all modular routers under API v1
api_v1 = settings.API_V1_STR
if production:
    from backend.app.core.owner import protect
    protect(app, settings)
else:
    app.include_router(auth.router, prefix=api_v1)
from backend.app.api import workspaces
from backend.app.core.observe import install
install(app, production)
app.include_router(workspaces.router, prefix=api_v1)
app.include_router(sources.router, prefix=api_v1)
app.include_router(collection.router, prefix=api_v1)
app.include_router(records.router, prefix=api_v1)
app.include_router(research.router, prefix=api_v1)
app.include_router(gaps.router, prefix=api_v1)
app.include_router(opportunities.router, prefix=api_v1)
app.include_router(datasets.router, prefix=api_v1)
app.include_router(tools.router, prefix=api_v1)
app.include_router(analytics.router, prefix=api_v1)
app.include_router(automation.router, prefix=api_v1)
app.include_router(notifications.router, prefix=api_v1)
app.include_router(ai.router, prefix=api_v1)
app.include_router(export.router, prefix=api_v1)
app.include_router(search.router, prefix=api_v1)
app.include_router(startups.router, prefix=api_v1)
app.include_router(ai_radar.router, prefix=api_v1)
app.include_router(briefings.router, prefix=api_v1)

# Serve Frontend static assets in production if available
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../frontend/dist"))
if os.path.exists(frontend_dist):
    app.mount("/assets", StaticFiles(directory=os.path.join(frontend_dist, "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa_app(full_path: str, request: Request):
        from fastapi import HTTPException
        if full_path.startswith("api/"):
            raise HTTPException(404)
        if full_path == "":
            if production:
                return FileResponse(os.path.join(frontend_dist, "landing.html"))
            return RedirectResponse("/desk.html")
        file_path = os.path.realpath(os.path.join(frontend_dist, full_path))
        if os.path.commonpath([frontend_dist, file_path]) != frontend_dist:
            raise HTTPException(404)
        if os.path.isfile(file_path) and not (production and full_path == "index.html"):
            if production and full_path == "desk.html":
                from fastapi.responses import HTMLResponse
                from pathlib import Path
                page = Path(file_path).read_text(encoding="utf-8")
                page = page.replace("<html ", f'<html data-workspace="{request.state.workspace}" data-queue="{int(bool(settings.REDIS_URL))}" ')
                return HTMLResponse(page.replace("<footer>", '<footer><form method="post" action="/signout"><button>Sign out</button></form>'))
            return FileResponse(file_path)
        if production:
            from pathlib import Path
            from fastapi.responses import HTMLResponse
            spa = Path(frontend_dist, "index.html").read_text(encoding="utf-8")
            return HTMLResponse(spa.replace("<html ", f'<html data-workspace="{request.state.workspace}" '))
        return FileResponse(os.path.join(frontend_dist, "index.html"))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)

