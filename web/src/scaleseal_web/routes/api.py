"""JSON API, version 1."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from psycopg import Connection

from .. import queries as q
from ..db import get_conn
from ..schemas import (
    BuildInfo,
    Claim,
    Inspection,
    Jurisdiction,
    Meta,
    Page,
    Source,
    Store,
    StoreDetail,
)
from ..summary import summarize
from .pages import STORE_ID

router = APIRouter(prefix="/api/v1", tags=["v1"])
Conn = Annotated[Connection[Any], Depends(get_conn)]
Status = Literal["failing", "mixed", "passing", "unknown"]
InspectionType = Literal["price_verification", "fuel_dispenser", "scale", "package", "other"]


def _base(request: Request) -> str:
    return request.app.state.settings.base_url or str(request.base_url).rstrip("/")


def _bbox(raw: str | None) -> q.BBox | None:
    try:
        return q.BBox.parse(raw)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.get("/meta", response_model=Meta, summary="Version, build and dataset totals")
def meta(request: Request, conn: Conn) -> Meta:
    stats = q.site_stats(conn)
    settings = request.app.state.settings
    return Meta(
        name=settings.site_name,
        build=BuildInfo(**settings.build.as_dict()),
        stores=stats["stores"],
        inspections=stats["inspections"],
        price_checks=stats["price_checks"],
        price_fails=stats["price_fails"],
        fines=stats["fines"],
        fines_total=float(stats["fines_total"]),
        jurisdictions=stats["jurisdictions"],
        sources=stats["sources"],
        last_loaded=stats["last_loaded"],
        has_demo_data=stats["has_demo"],
    )


@router.get("/stores", response_model=Page, summary="Search stores")
def stores(
    request: Request,
    conn: Conn,
    q_: Annotated[str | None, Query(alias="q", max_length=120, description="Name, address, city or ZIP")] = None,
    state: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    status: Status | None = None,
    chain: Annotated[str | None, Query(max_length=80)] = None,
    bbox: Annotated[str | None, Query(description="west,south,east,north in degrees")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> Page:
    rows, total = q.search_stores(
        conn, q=q_, state=state, status=status, chain=chain, bbox=_bbox(bbox), limit=limit, offset=offset
    )
    base = _base(request)
    next_url = None
    if offset + limit < total:
        params = {k: v for k, v in request.query_params.items() if k != "offset"}
        params["offset"] = str(offset + limit)
        next_url = f"{base}/api/v1/stores?{urlencode(params)}"
    return Page(data=[Store.from_row(r, base) for r in rows], total=total, next=next_url)


def _store_or_404(conn: Connection[Any], store_id: str) -> dict[str, Any]:
    store = q.get_store(conn, store_id) if STORE_ID.match(store_id) else None
    if store is None:
        raise HTTPException(404, "store not found")
    return store


@router.get("/stores/{store_id}", response_model=StoreDetail, summary="One store, with its plain-words summary")
def store(request: Request, conn: Conn, store_id: str) -> StoreDetail:
    row = _store_or_404(conn, store_id)
    claims = summarize(q.store_records(conn, store_id))
    offices = [
        {
            k: o.get(k)
            for k in (
                "code",
                "name",
                "agency",
                "division",
                "website",
                "complaint_url",
                "complaint_email",
                "complaint_phone",
            )
        }
        for o in q.jurisdiction_for_store(conn, row)
    ]
    base_store = Store.from_row(row, _base(request))
    return StoreDetail(**base_store.model_dump(), summary=[Claim(**c.as_dict()) for c in claims], offices=offices)


@router.get("/stores/{store_id}/inspections", response_model=list[Inspection], summary="A store's full record")
def store_inspections(conn: Conn, store_id: str) -> list[Inspection]:
    _store_or_404(conn, store_id)
    return [Inspection.from_row(r, store_id) for r in q.store_records(conn, store_id)]


@router.get("/inspections", response_model=Page, summary="Inspection and penalty records, oldest id first")
def inspections(
    request: Request,
    conn: Conn,
    jurisdiction: Annotated[str | None, Query(max_length=40)] = None,
    state: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    store_id: Annotated[str | None, Query(pattern=r"^[0-9a-f]{12}$")] = None,
    type: InspectionType | None = None,
    result: Literal["pass", "fail", "unknown"] | None = None,
    record_type: Literal["inspection", "penalty"] | None = None,
    since: date | None = None,
    until: date | None = None,
    after_id: Annotated[int | None, Query(ge=0, description="Return records with id greater than this")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
) -> Page:
    rows = q.list_inspections(
        conn,
        jurisdiction=jurisdiction,
        state=state,
        store_id=store_id,
        inspection_type=type,
        result=result,
        record_type=record_type,
        since=since,
        until=until,
        after_id=after_id,
        limit=limit,
    )
    next_url = None
    if len(rows) == limit:
        params = {k: v for k, v in request.query_params.items() if k != "after_id"}
        params["after_id"] = str(rows[-1]["id"])
        next_url = f"{_base(request)}/api/v1/inspections?{urlencode(params)}"
    return Page(data=[Inspection.from_row(r) for r in rows], next=next_url)


@router.get("/map.geojson", summary="Stores as GeoJSON points for maps")
def map_geojson(
    conn: Conn,
    bbox: Annotated[str | None, Query(description="west,south,east,north in degrees")] = None,
    status: Status | None = None,
) -> dict[str, Any]:
    return q.map_features(conn, bbox=_bbox(bbox), status=status)


@router.get("/jurisdictions", response_model=list[Jurisdiction], summary="Agencies, contacts and coverage")
def jurisdictions(conn: Conn) -> list[Jurisdiction]:
    return [Jurisdiction.from_row(r) for r in q.list_jurisdictions(conn)]


@router.get("/jurisdictions/{code}", response_model=Jurisdiction, summary="One agency")
def jurisdiction(conn: Conn, code: str) -> Jurisdiction:
    row = next((r for r in q.list_jurisdictions(conn) if r["code"] == code.upper()), None)
    if row is None:
        raise HTTPException(404, "jurisdiction not found")
    return Jurisdiction.from_row(row)


@router.get("/sources", response_model=list[Source], summary="Every document loaded, with its checksum")
def sources(conn: Conn) -> list[Source]:
    return [Source(**r) for r in q.list_sources(conn)]
