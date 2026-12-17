"""The jurisdiction directory and the source catalog, both shipped as YAML."""

from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import yaml

from .adapters import Adapter, get_adapter

JURISDICTION_FIELDS = (
    "code", "name", "level", "state", "county", "agency", "division", "website",
    "complaint_url", "complaint_email", "complaint_phone", "records_url", "records_email",
    "records_law_name", "records_law_citation", "price_check_threshold", "last_verified", "notes",
)  # fmt: skip


def _data_text(name: str) -> str:
    return resources.files("scaleseal_pipeline.data").joinpath(name).read_text(encoding="utf-8")


def load_jurisdictions(path: str | Path | None = None) -> list[dict[str, Any]]:
    text = Path(path).read_text(encoding="utf-8") if path else _data_text("jurisdictions.yaml")
    entries = (yaml.safe_load(text) or {}).get("jurisdictions", [])
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for entry in entries:
        unknown = set(entry) - set(JURISDICTION_FIELDS)
        if unknown:
            raise ValueError(f"{entry.get('code')}: unknown fields {sorted(unknown)}")
        for required in ("code", "name", "level", "state", "agency"):
            if not entry.get(required):
                raise ValueError(f"{entry.get('code')}: missing {required}")
        if entry["code"] in seen:
            raise ValueError(f"duplicate jurisdiction {entry['code']}")
        seen.add(entry["code"])
        out.append({name: entry.get(name) for name in JURISDICTION_FIELDS})
    return out


@dataclass
class CatalogSource:
    key: str
    adapter: str
    jurisdiction: str
    title: str
    homepage: str | None = None
    status: str = "unverified"
    options: dict[str, Any] = field(default_factory=dict)

    def build(self) -> Adapter:
        return get_adapter(self.adapter)(**self.options)


def load_catalog(path: str | Path | None = None) -> list[CatalogSource]:
    text = Path(path).read_text(encoding="utf-8") if path else _data_text("catalog.yaml")
    return [CatalogSource(**entry) for entry in (yaml.safe_load(text) or {}).get("sources", [])]


def catalog_source(key: str, path: str | Path | None = None) -> CatalogSource:
    for source in load_catalog(path):
        if source.key == key:
            return source
    known = ", ".join(s.key for s in load_catalog(path))
    raise KeyError(f"no catalog source {key!r}; known sources: {known}")
