"""CSV downloads, streamed straight from PostgreSQL with COPY."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from psycopg import Connection, sql

from scaleseal_pipeline.canonical import template_csv

from .. import queries as q
from ..db import get_conn
from .pages import STORE_ID

router = APIRouter(prefix="/downloads", tags=["downloads"])
Conn = Annotated[Connection[Any], Depends(get_conn)]


def _stream(request: Request, query: str, params: dict[str, Any], filename: str) -> StreamingResponse:
    database = request.app.state.db
    statement = sql.SQL("COPY ({}) TO STDOUT WITH (FORMAT csv, HEADER)").format(sql.SQL(query))

    def chunks() -> Iterator[bytes]:
        with database.connection() as conn, conn.cursor() as cur, cur.copy(statement, params) as copy:
            for chunk in copy:
                yield bytes(chunk)

    return StreamingResponse(
        chunks(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "public, max-age=300"},
    )


@router.get("/inspections.csv", summary="Inspection and penalty records as CSV")
def inspections_csv(
    request: Request,
    jurisdiction: Annotated[str | None, Query(max_length=40)] = None,
    state: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    type: Literal["price_verification", "fuel_dispenser", "scale", "package", "other"] | None = None,
    result: Literal["pass", "fail", "unknown"] | None = None,
    record_type: Literal["inspection", "penalty"] | None = None,
    since: date | None = None,
    until: date | None = None,
) -> StreamingResponse:
    query, params = q.inspections_export_query(
        jurisdiction=jurisdiction,
        state=state,
        inspection_type=type,
        result=result,
        record_type=record_type,
        since=since,
        until=until,
    )
    suffix = "-".join(p for p in (jurisdiction or state, type, result) if p)
    return _stream(request, query, params, f"scaleseal-inspections{'-' + suffix.lower() if suffix else ''}.csv")


@router.get("/stores.csv", summary="Stores with their current status as CSV")
def stores_csv(
    request: Request,
    state: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    status: Literal["failing", "mixed", "passing", "unknown"] | None = None,
) -> StreamingResponse:
    query, params = q.stores_export_query(state=state, status=status)
    return _stream(request, query, params, "scaleseal-stores.csv")


@router.get("/stores/{store_id}.csv", summary="One store's records as CSV")
def store_csv(request: Request, conn: Conn, store_id: str) -> StreamingResponse:
    if not STORE_ID.match(store_id) or q.get_store(conn, store_id) is None:
        raise HTTPException(404, "store not found")
    query, params = q.inspections_export_query(store_id=store_id)
    return _stream(request, query, params, f"scaleseal-store-{store_id}.csv")


@router.get("/jurisdictions.csv", summary="The agency directory as CSV")
def jurisdictions_csv(request: Request) -> StreamingResponse:
    return _stream(request, "SELECT * FROM jurisdictions ORDER BY code", {}, "scaleseal-jurisdictions.csv")


@router.get("/template.csv", response_class=PlainTextResponse, summary="Empty canonical CSV template")
def template() -> PlainTextResponse:
    return PlainTextResponse(
        template_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="scaleseal-canonical-template.csv"'},
    )
