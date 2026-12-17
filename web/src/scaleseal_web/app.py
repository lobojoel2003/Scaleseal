"""Application factory."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from importlib import resources
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import formatting
from .config import Settings
from .db import Database
from .routes import api, downloads, pages

API_DESCRIPTION = """
Public weights-and-measures inspection records: price-scanner checks, fuel-pump
tests, scale tests and fines, gathered from state and county publications and
records requests.

* No key needed. Please be gentle: cache what you download.
* Bulk data: `/downloads/inspections.csv` and `/downloads/stores.csv` take the same filters.
* Every record links to its source (`source_url`). Cite the agency, not Scaleseal.
"""


def _templates(settings: Settings) -> Jinja2Templates:
    directory = str(resources.files("scaleseal_web").joinpath("templates"))
    templates = Jinja2Templates(directory=directory)
    env = templates.env
    env.globals.update(
        settings=settings,
        build=settings.build,
        status_meta=formatting.STATUS_META,
        result_meta=formatting.RESULT_META,
        type_labels=formatting.TYPE_LABELS,
        static_url=lambda path: f"/static/{path}?v={settings.build.version}",
    )
    env.filters.update(
        date=formatting.fmt_date,
        money=formatting.fmt_money,
        pct=formatting.fmt_pct,
        num=formatting.fmt_int,
        compact=formatting.compact,
        type_label=formatting.type_label,
        stage_label=formatting.stage_label,
        overcharge_rate=formatting.overcharge_rate,
        tojson_attr=lambda value: json.dumps(value, default=str),
    )
    return templates


def _csp(settings: Settings, path: str) -> str:
    if path.startswith("/api/docs"):
        return (
            "default-src 'self'; script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; img-src 'self' data: https://fastapi.tiangolo.com; "
            "frame-ancestors 'none'"
        )
    tiles = f" {settings.tile_origin}" if settings.tile_origin else ""
    return (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        f"img-src 'self' data:{tiles}; connect-src 'self'; font-src 'self'; "
        "form-action 'self'; frame-ancestors 'none'; base-uri 'self'; object-src 'none'"
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.database_url, settings.pool_min, settings.pool_max)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        database.open()
        try:
            yield
        finally:
            database.close()

    app = FastAPI(
        title=f"{settings.site_name} API",
        version=settings.build.version,
        description=API_DESCRIPTION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
        license_info={"name": "AGPL-3.0-or-later", "identifier": "AGPL-3.0-or-later"},
    )
    app.state.settings = settings
    app.state.db = database
    app.state.templates = _templates(settings)

    app.mount("/static", StaticFiles(packages=[("scaleseal_web", "static")]), name="static")
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", _csp(settings, request.url.path))
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Permissions-Policy", "geolocation=(self), camera=(), microphone=()")
        response.headers.setdefault("X-Scaleseal-Version", settings.build.semver)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "public, max-age=604800"
        return response

    def _wants_json(request: Request) -> bool:
        return request.url.path.startswith(("/api/", "/downloads/")) or "application/json" in request.headers.get(
            "accept", ""
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        if _wants_json(request):
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
        templates: Jinja2Templates = request.app.state.templates
        return templates.TemplateResponse(
            request,
            "error.html",
            {"status_code": exc.status_code, "detail": exc.detail if exc.status_code != 404 else None},
            status_code=exc.status_code,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:
        if _wants_json(request):
            errors: list[dict[str, Any]] = [{"loc": list(e.get("loc", [])), "msg": e.get("msg")} for e in exc.errors()]
            return JSONResponse({"detail": errors}, status_code=422)
        templates: Jinja2Templates = request.app.state.templates
        return templates.TemplateResponse(
            request, "error.html", {"status_code": 400, "detail": "Some of the values in that request look wrong."}, 400
        )

    app.include_router(pages.router)
    app.include_router(api.router)
    app.include_router(downloads.router)
    return app
