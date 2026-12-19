"""FastAPI application: server-rendered pages (Jinja + htmx), login, admin pages."""

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx2
from fastapi import FastAPI, Request, status
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlmodel import Session
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from bench import __version__, auth, prompts
from bench.activity import THROTTLE_SECONDS, ActivityMarker
from bench.db import make_engine, migrate
from bench.images import with_figures
from bench.llm.http import make_http_client
from bench.orders import CONDITIONS, MODES
from bench.providers import StudyConfig, load_config, provider_label
from bench.ris.client import RisClient
from bench.rismcp.norms import RisClient as NormsClient
from bench.settings import SESSION_SECRET, Settings, get_settings
from bench.web import (
    calibration,
    cases,
    checklists,
    dashboard,
    i18n,
    orders,
    pages,
    study,
)
from bench.web import prompts as prompt_pages

log = logging.getLogger(__name__)
HERE = Path(__file__).parent

PAGE_NOT_FOUND = "Seite nicht gefunden"
ROLE_LABELS = {
    "pending": "wartet auf Freischaltung",
    "viewer": "Lesezugriff",
    "expert": "Juristin / Jurist",
    "admin": "Administration",
}


def read_config(settings: Settings) -> tuple[StudyConfig | None, str | None]:
    """The app starts even with a broken config; the providers page shows the error."""
    try:
        return load_config(settings.config_path), None
    except FileNotFoundError:
        return None, f"Datei nicht gefunden: {settings.config_path}"
    except (ValidationError, ValueError) as exc:
        return None, str(exc)


def create_app(
    settings: Settings | None = None,
    *,
    http_client: httpx2.AsyncClient | None = None,
    ris: RisClient | None = None,
    norms: NormsClient | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.db_url)

    marker = ActivityMarker(settings.activity_file) if settings.activity_file else None

    async def mark_busy(app: FastAPI, marker: ActivityMarker) -> None:
        """Background tasks (e.g. a case import) count as activity while they run."""
        while True:
            if app.state.tasks:
                marker.touch()
            await asyncio.sleep(THROTTLE_SECONDS)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        migrate(engine)
        with Session(engine) as db:
            if added := prompts.seed(db):
                log.info("prompts seeded: %s", ", ".join(added))
            db.commit()
        busy = asyncio.create_task(mark_busy(app, marker)) if marker else None
        yield
        if busy:
            busy.cancel()
        for task in list(app.state.tasks):
            task.cancel()
        await app.state.ris.aclose()
        await app.state.norms.aclose()
        await app.state.http_client.aclose()
        engine.dispose()

    app = FastAPI(title="ratio-lab", version=__version__, lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.oauth = auth.make_oauth(settings)
    app.state.config, app.state.config_error = read_config(settings)
    app.state.http_client = http_client or make_http_client()
    app.state.ris = ris or RisClient()  # case law: decisions to import (admin only)
    # legislation, as the tool fetches it: the Rechtslage check of a case
    app.state.norms = norms or NormsClient(data_dir=settings.data_dir)
    app.state.rechtslage_running = set()  # case ids whose check runs now
    app.state.tasks = set()

    templates = Jinja2Templates(directory=HERE / "templates")
    i18n.setup(templates.env)
    templates.env.globals["role_labels"] = ROLE_LABELS
    templates.env.globals["app_version"] = __version__
    templates.env.globals["condition_labels"] = CONDITIONS
    templates.env.globals["mode_labels"] = MODES
    templates.env.filters["with_figures"] = with_figures
    templates.env.filters["provider_label"] = provider_label
    app.state.templates = templates

    session_secret = settings.secret(SESSION_SECRET)
    if session_secret is None:
        if not settings.dev_login:
            raise RuntimeError(f"secret {SESSION_SECRET} is not set")
        session_secret = "dev-insecure"  # local development only
    # Authlib keeps the OAuth state in this short-lived cookie session.
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_secret,
        session_cookie="bench_oauth",
        https_only=settings.secure_cookies,
        max_age=600,
    )

    @app.exception_handler(auth.LoginRequired)
    async def _login_required(request: Request, _exc: auth.LoginRequired) -> Response:
        if request.headers.get("hx-request"):
            return Response(
                status_code=status.HTTP_401_UNAUTHORIZED, headers={"HX-Redirect": "/login"}
            )
        return RedirectResponse("/login", status.HTTP_303_SEE_OTHER)

    @app.exception_handler(StarletteHTTPException)
    async def _refused(request: Request, exc: StarletteHTTPException) -> Response:
        """A refusal (400, 403, 404, 409 …) as a page with the message and a way back, for a
        browser; htmx and other clients keep the JSON answer."""
        browser = "text/html" in request.headers.get("accept", "")
        if not browser or request.headers.get("hx-request") or not 400 <= exc.status_code < 500:
            return await http_exception_handler(request, exc)
        referer = request.headers.get("referer", "")
        own = str(request.base_url)
        back = referer if referer.startswith(own) and referer != str(request.url) else "/"
        with Session(engine) as db:
            user = auth.optional_user(request, db)
            return templates.TemplateResponse(
                request,
                "error.html",
                {
                    "user": user,
                    # Starlette's own 404 says "Not Found"; ours name what is missing
                    "message": PAGE_NOT_FOUND if exc.detail == "Not Found" else str(exc.detail),
                    "back": back,
                    "lang_href": {
                        lang: f"{back}{'&' if '?' in back else '?'}lang={lang}"
                        for lang in i18n.LANGS
                    },
                },
                status_code=exc.status_code,
                headers=getattr(exc, "headers", None),
            )

    @app.middleware("http")
    async def _language(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """German unless ``?lang=en`` or the cookie says otherwise; ``?lang`` sets the cookie."""
        query = request.query_params.get("lang")
        with i18n.language(i18n.pick(query, request.cookies.get(i18n.COOKIE))):
            response = await call_next(request)
        if query in i18n.LANGS:
            response.set_cookie(
                i18n.COOKIE,
                query,
                max_age=365 * 24 * 3600,
                samesite="lax",
                secure=settings.secure_cookies,
            )
        return response

    if marker:

        @app.middleware("http")
        async def _mark_activity(
            request: Request, call_next: Callable[[Request], Awaitable[Response]]
        ) -> Response:
            if request.url.path != "/health":  # fly's health checks are not use
                marker.touch()
            return await call_next(request)

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
    app.include_router(auth.router)
    app.include_router(pages.router)
    app.include_router(cases.router)
    app.include_router(prompt_pages.router)
    app.include_router(orders.router)
    app.include_router(checklists.router)
    app.include_router(calibration.router)
    app.include_router(dashboard.router)
    app.include_router(study.router)
    return app
