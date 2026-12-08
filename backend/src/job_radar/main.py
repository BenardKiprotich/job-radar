"""Application factory: wires config, middleware, error handlers and routers."""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from job_radar.config.database import get_engine
from job_radar.config.logging import configure_logging
from job_radar.config.settings import Settings, get_settings
from job_radar.modules.admin.router import router as admin_data_router
from job_radar.modules.ai.router import router as ai_router
from job_radar.modules.apply.router import router as apply_router
from job_radar.modules.digest.router import router as digest_router
from job_radar.modules.discovery.router import router as discovery_router
from job_radar.modules.employers.router import router as employers_router
from job_radar.modules.health.router import router as health_router
from job_radar.modules.hunt.router import router as hunt_router
from job_radar.modules.ingestion import service as ingestion_service
from job_radar.modules.ingestion.router import router as ingestion_router
from job_radar.modules.jobs.router import admin_router as admin_router
from job_radar.modules.jobs.router import router as jobs_router
from job_radar.modules.notifications.router import router as notifications_router
from job_radar.modules.preferences.router import router as preferences_router
from job_radar.modules.searches.router import router as searches_router
from job_radar.modules.stats.router import router as stats_router
from job_radar.modules.system.router import router as system_router
from job_radar.shared.exceptions import register_exception_handlers
from job_radar.shared.middleware import RequestLoggingMiddleware

API_PREFIX = "/api/v1"

# Browser origins on a private network (http only: there is no HTTPS on a home network).
LAN_ORIGIN = (
    r"^http://("
    r"10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}"
    r"|[A-Za-z0-9-]+\.local"
    r")(:\d+)?$"
)

OPENAPI_TAGS = [
    {"name": "Employers", "description": "Companies whose career pages / ATS boards are tracked."},
    {"name": "Jobs", "description": "Job postings with freshness tracking (open/closed)."},
    {
        "name": "Hunt",
        "description": "Your job hunt: jobs analysed against your role profile, with saved / applied decisions.",
    },
    {
        "name": "Stats",
        "description": "Aggregations: top titles, employers, trends, skills, summary.",
    },
    {
        "name": "Digest",
        "description": "What changed since your last visit: new jobs, closing soon, follow-ups.",
    },
    {
        "name": "Notifications",
        "description": "Desktop / e-mail announcements of new matches after a scan.",
    },
    {"name": "Saved searches", "description": "Named filter sets for the Jobs and My hunt pages."},
    {
        "name": "System",
        "description": "Health of the database, scans, sources, e-mail and the machine it runs on.",
    },
    {
        "name": "AI",
        "description": "Optional local AI (Ollama): advert requirements, eligibility, CV evidence, chat.",
    },
    {
        "name": "Apply",
        "description": "Help applying to one job: your CV ordered for it, a cover letter, interview questions.",
    },
    {"name": "Ingestion", "description": "Trigger and inspect scrape runs."},
    {"name": "Admin", "description": "Maintenance operations such as retention purges."},
    {"name": "Health", "description": "Liveness and readiness probes (outside /api/v1)."},
]

DESCRIPTION = """
Job Radar collects job postings straight from employers' own career pages and public ATS
endpoints (Greenhouse, Lever, Ashby, Workable, SmartRecruiters), tracks when each posting
appears and disappears, and exposes the data via this REST API.

**Auth:** write/admin/ingestion endpoints require the `X-API-Key` header when the server has
`JOBRADAR_API_KEY` configured. **Errors** always use the `{ "error": {...} }` envelope.
"""


def _start_catch_up(settings: Settings) -> None:
    """Optional start-up scan (UI setting). Runs in a daemon thread so startup is not delayed."""

    def work() -> None:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        try:
            ingestion_service.catch_up_if_stale(sessionmaker(bind=engine), settings)
        except Exception:
            logging.getLogger(__name__).exception("catch_up_scan_failed")
        finally:
            engine.dispose()

    threading.Thread(target=work, name="catch-up-scan", daemon=True).start()


def _lifespan(settings: Settings):  # type: ignore[no-untyped-def]
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        _start_catch_up(settings)
        yield
        get_engine().dispose()  # close pooled DB connections on shutdown

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)

    app = FastAPI(
        title="Job Radar API",
        description=DESCRIPTION,
        version="0.1.0",
        contact={"name": "Job Radar maintainer", "url": "https://example.com/job-radar"},
        openapi_tags=OPENAPI_TAGS,
        lifespan=_lifespan(settings),
    )

    register_exception_handlers(app)

    # Middleware order: the LAST one added is the OUTERMOST. CORS must wrap the logging
    # middleware so even our generated 500 responses carry CORS headers.
    app.add_middleware(RequestLoggingMiddleware, max_body_bytes=settings.log_body_max_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=LAN_ORIGIN if settings.cors_allow_lan else None,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[
            "X-Request-ID",
            "Content-Disposition",
            "X-Ordering",
            "X-Letter-Source",
            "X-Letter-Notes",
        ],
    )

    app.include_router(health_router)

    api_v1 = APIRouter(prefix=API_PREFIX)
    api_v1.include_router(discovery_router)  # before employers: "/employers/discover"
    api_v1.include_router(employers_router)
    api_v1.include_router(jobs_router)
    api_v1.include_router(ingestion_router)
    api_v1.include_router(stats_router)
    api_v1.include_router(hunt_router)
    api_v1.include_router(admin_router)
    api_v1.include_router(admin_data_router)
    api_v1.include_router(preferences_router)
    api_v1.include_router(digest_router)
    api_v1.include_router(searches_router)
    api_v1.include_router(notifications_router)
    api_v1.include_router(system_router)
    api_v1.include_router(ai_router)
    api_v1.include_router(apply_router)
    app.include_router(api_v1)
    return app
