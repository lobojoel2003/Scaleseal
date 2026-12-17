"""Adapter interface.

An adapter knows one publisher: where its documents live (:meth:`discover`)
and how to turn one document into canonical records (:meth:`parse`).
Parsing is a pure function of the document bytes so it can be tested with
saved fixtures and re-run on archived copies.
"""

from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, ClassVar

from ..models import Record

if TYPE_CHECKING:
    import httpx


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class SourceDocument:
    """One fetched or supplied document: a web page, a CSV, a spreadsheet."""

    url: str | None
    title: str
    content: bytes
    content_type: str | None = None
    retrieved_at: datetime = field(default_factory=utcnow)
    kind: str = "published"

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()

    def text(self) -> str:
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                return self.content.decode(encoding)
            except UnicodeDecodeError:
                continue
        return self.content.decode("utf-8", errors="replace")


@dataclass
class ParseReport:
    """What happened when an adapter parsed one document."""

    records: list[Record] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class Adapter(ABC):
    """Base class for every source adapter."""

    #: Registry key, e.g. ``nc-ncda-price-scanning``.
    key: ClassVar[str]
    #: Human title shown in ``scaleseal sources``.
    title: ClassVar[str]
    #: Jurisdiction code whose records this adapter produces (``NC``).
    jurisdiction: ClassVar[str]
    #: Where a person can read the source themselves.
    homepage: ClassVar[str | None] = None
    #: published | records_request
    kind: ClassVar[str] = "published"

    def __init__(self, **options: Any) -> None:
        self.options = options

    def discover(self, client: httpx.Client) -> list[str]:
        """Return URLs of documents to fetch. Adapters fed by files return []."""
        return []

    def fetch(self, client: httpx.Client, url: str) -> SourceDocument:
        from ..http import fetch

        return fetch(client, url, kind=self.kind)

    @abstractmethod
    def parse(self, document: SourceDocument) -> ParseReport:
        """Turn one document into canonical records."""

    def iter_parse(self, document: SourceDocument) -> Iterator[Record]:
        yield from self.parse(document).records


_REGISTRY: dict[str, type[Adapter]] = {}


def register(cls: type[Adapter]) -> type[Adapter]:
    if cls.key in _REGISTRY:
        raise ValueError(f"duplicate adapter key {cls.key}")
    _REGISTRY[cls.key] = cls
    return cls


def registry() -> dict[str, type[Adapter]]:
    return dict(_REGISTRY)


def get_adapter(key: str) -> type[Adapter]:
    try:
        return _REGISTRY[key]
    except KeyError:
        known = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"unknown adapter {key!r}; known adapters: {known}") from None
