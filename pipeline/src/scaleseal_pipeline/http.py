"""HTTP fetching with a polite user agent, retries and content hashing."""

from __future__ import annotations

import os

import httpx

from . import __version__
from .adapters.base import SourceDocument, utcnow

USER_AGENT = (
    f"Scaleseal/{__version__} (+https://github.com/lobojoel2003/Scaleseal; "
    "open data on weights-and-measures inspections)"
)


def make_client(timeout: float = 60.0) -> httpx.Client:
    transport = httpx.HTTPTransport(retries=3)
    return httpx.Client(
        headers={"User-Agent": os.environ.get("SCALESEAL_USER_AGENT", USER_AGENT)},
        timeout=timeout,
        follow_redirects=True,
        transport=transport,
    )


def fetch(client: httpx.Client, url: str, *, title: str | None = None, kind: str = "published") -> SourceDocument:
    response = client.get(url)
    response.raise_for_status()
    return SourceDocument(
        url=str(response.url),
        title=title or url,
        content=response.content,
        content_type=response.headers.get("content-type"),
        retrieved_at=utcnow(),
        kind=kind,
    )
