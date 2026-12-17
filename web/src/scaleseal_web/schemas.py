"""Response models for the JSON API (they also document it at /api/docs)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class BuildInfo(BaseModel):
    version: str
    build_number: str | None = None
    git_sha: str | None = None
    build_date: str | None = None


class Meta(BaseModel):
    name: str
    build: BuildInfo
    stores: int
    inspections: int
    price_checks: int
    price_fails: int
    fines: int
    fines_total: float
    jurisdictions: int
    sources: int
    last_loaded: datetime | None
    has_demo_data: bool
    license: str = "Data: as published by each agency. Software: AGPL-3.0 (web) and Apache-2.0 (pipeline)."


class Store(BaseModel):
    id: str
    name: str
    chain: str | None = None
    store_number: str | None = None
    address: str | None = None
    city: str | None = None
    state: str
    zip: str | None = None
    county: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    status: Literal["failing", "mixed", "passing", "unknown"] = "unknown"
    price_checks: int = 0
    price_fails: int = 0
    recent_price_checks: int = 0
    recent_price_fails: int = 0
    fines_count: int = 0
    fines_total: float = 0
    last_inspection_date: date | None = None
    url: str

    @classmethod
    def from_row(cls, row: dict[str, Any], base_url: str) -> Store:
        data: dict[str, Any] = {k: row.get(k) for k in cls.model_fields if k != "url"}
        for key in ("price_checks", "price_fails", "recent_price_checks", "recent_price_fails", "fines_count"):
            data[key] = data.get(key) or 0
        data["fines_total"] = float(row.get("fines_total") or 0)
        data["status"] = row.get("status") or "unknown"
        return cls.model_validate({**data, "url": f"{base_url}/stores/{row['id']}"})


class Claim(BaseModel):
    text: str = Field(description="One plain-words sentence about the store's record")
    refs: list[int] = Field(description="Ids of the inspection records the sentence rests on")
    tone: Literal["bad", "good", "neutral"]


class StoreDetail(Store):
    summary: list[Claim]
    offices: list[dict[str, Any]]


class Inspection(BaseModel):
    id: int
    store_id: str
    store_name: str | None = None
    record_type: Literal["inspection", "penalty"]
    inspection_date: date
    date_precision: Literal["day", "month"]
    inspection_type: str
    inspection_stage: str | None = None
    result: Literal["pass", "fail", "unknown"]
    items_checked: int | None = None
    overcharges: int | None = None
    undercharges: int | None = None
    overcharge_rate: float | None = None
    devices_tested: int | None = None
    devices_rejected: int | None = None
    seal_status: str | None = None
    penalty_amount: float | None = None
    notes: str | None = None
    source_url: str | None = None
    source_title: str | None = None
    source_kind: str | None = None
    jurisdiction_code: str

    @classmethod
    def from_row(cls, row: dict[str, Any], store_id: str | None = None) -> Inspection:
        data: dict[str, Any] = {k: row.get(k) for k in cls.model_fields}
        data["store_id"] = row.get("store_id") or store_id
        if data.get("overcharge_rate") is None and row.get("items_checked") and row.get("overcharges") is not None:
            data["overcharge_rate"] = row["overcharges"] / row["items_checked"]
        for key in ("overcharge_rate", "penalty_amount"):
            if data.get(key) is not None:
                data[key] = float(data[key])
        return cls.model_validate(data)


class Page(BaseModel):
    data: list[Any]
    total: int | None = None
    next: str | None = None


class Jurisdiction(BaseModel):
    code: str
    name: str
    level: str
    state: str
    county: str | None = None
    agency: str
    division: str | None = None
    website: str | None = None
    complaint_url: str | None = None
    complaint_email: str | None = None
    complaint_phone: str | None = None
    records_url: str | None = None
    records_email: str | None = None
    records_law_name: str | None = None
    records_law_citation: str | None = None
    price_check_threshold: float | None = None
    last_verified: date | None = None
    records: int = 0
    stores: int = 0
    first_date: date | None = None
    last_date: date | None = None

    @classmethod
    def from_row(cls, row: dict[str, Any]) -> Jurisdiction:
        data: dict[str, Any] = {k: row.get(k) for k in cls.model_fields}
        data["records"] = data.get("records") or 0
        data["stores"] = data.get("stores") or 0
        if data.get("price_check_threshold") is not None:
            data["price_check_threshold"] = float(data["price_check_threshold"])
        return cls.model_validate(data)


class Source(BaseModel):
    id: int
    source_key: str
    adapter: str
    kind: str
    jurisdiction_code: str | None
    title: str
    url: str | None
    content_sha256: str
    retrieved_at: datetime
    loaded_at: datetime
    records: int
    warning_count: int
