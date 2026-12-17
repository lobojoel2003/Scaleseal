"""Template rendering helper."""

from __future__ import annotations

import time
from typing import Any

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

_DEMO_TTL = 60.0


def has_demo_data(request: Request) -> bool:
    """Whether fictional demo data is loaded; cached for a minute."""
    state = request.app.state
    cached = getattr(state, "demo_flag", None)
    now = time.monotonic()
    if cached is not None and now - cached[1] < _DEMO_TTL:
        return bool(cached[0])
    try:
        with state.db.connection() as conn:
            row = conn.execute("SELECT EXISTS (SELECT 1 FROM sources WHERE kind = 'demo') AS demo").fetchone()
        flag = bool(row and row["demo"])
    except Exception:
        flag = False
    state.demo_flag = (flag, now)
    return flag


def render(request: Request, template: str, context: dict[str, Any], status_code: int = 200) -> HTMLResponse:
    templates: Jinja2Templates = request.app.state.templates
    context = {"has_demo_data": has_demo_data(request), **context}
    return templates.TemplateResponse(request, template, context, status_code=status_code)


def absolute(request: Request, path: str) -> str:
    """An absolute URL for links that leave the site (letters, emails)."""
    base = request.app.state.settings.base_url or str(request.base_url).rstrip("/")
    return base.rstrip("/") + path
