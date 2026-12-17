"""HTML pages."""

from __future__ import annotations

import math
import re
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from psycopg import Connection

from .. import queries as q
from ..db import get_conn
from ..formatting import STATUS_META, TYPE_LABELS, overcharge_rate
from ..letters import FORM_HINTS, PROBLEMS, complaint_letter, records_request_letter
from ..rendering import absolute, render
from ..summary import headline, summarize

router = APIRouter(include_in_schema=False)
Conn = Annotated[Connection[Any], Depends(get_conn)]
STORE_ID = re.compile(r"^[0-9a-f]{12}$")
PAGE_SIZE = 25


def _clean(value: str | None, limit: int = 120) -> str | None:
    if value is None:
        return None
    value = value.strip()[:limit]
    return value or None


def _status(value: str | None) -> str | None:
    return value if value in q.STATUSES else None


def _state(value: str | None) -> str | None:
    value = _clean(value, 2)
    return value.upper() if value and value.isalpha() else None


@router.get("/", response_class=HTMLResponse)
def home(request: Request, conn: Conn) -> HTMLResponse:
    stats = q.site_stats(conn)
    jurisdictions = [j for j in q.list_jurisdictions(conn) if j["records"]]
    return render(
        request,
        "index.html",
        {
            "stats": stats,
            "failures": q.recent_failures(conn, limit=6),
            "jurisdictions": jurisdictions,
        },
    )


@router.get("/search", response_class=HTMLResponse)
def search(
    request: Request,
    conn: Conn,
    q_: Annotated[str | None, Query(alias="q", max_length=120)] = None,
    state: Annotated[str | None, Query(max_length=2)] = None,
    status: str | None = None,
    page: Annotated[int, Query(ge=1, le=1000)] = 1,
) -> HTMLResponse:
    query = _clean(q_)
    rows, total = q.search_stores(
        conn, q=query, state=_state(state), status=_status(status), limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE
    )
    states = sorted({j["state"] for j in q.list_jurisdictions(conn) if j["records"]})
    return render(
        request,
        "search.html",
        {
            "query": query or "",
            "state": _state(state) or "",
            "status": _status(status) or "",
            "stores": rows,
            "total": total,
            "page": page,
            "pages": max(1, math.ceil(total / PAGE_SIZE)),
            "states": states,
        },
    )


def _load_store(conn: Connection[Any], store_id: str) -> dict[str, Any]:
    if not STORE_ID.match(store_id):
        raise HTTPException(404)
    store = q.get_store(conn, store_id)
    if store is None:
        raise HTTPException(404)
    return store


@router.get("/stores/{store_id}", response_class=HTMLResponse)
def store_page(request: Request, conn: Conn, store_id: str) -> HTMLResponse:
    store = _load_store(conn, store_id)
    records = q.store_records(conn, store_id)
    claims = summarize(records)
    numbers = {r["id"]: n for n, r in enumerate(reversed(records), start=1)}
    checks = [
        {
            "id": r["id"],
            "n": numbers[r["id"]],
            "date": r["inspection_date"].isoformat(),
            "precision": r["date_precision"],
            "rate": overcharge_rate(r),
            "items": r["items_checked"],
            "over": r["overcharges"],
            "result": r["result"],
        }
        for r in reversed(records)
        if r["record_type"] == "inspection"
        and r["inspection_type"] == "price_verification"
        and overcharge_rate(r) is not None
    ]
    offices = q.jurisdiction_for_store(conn, store)
    thresholds = [float(o["price_check_threshold"]) for o in offices if o.get("price_check_threshold")]
    years: dict[int, list[dict[str, Any]]] = {}
    for record in records:
        years.setdefault(record["inspection_date"].year, []).append(record)
    return render(
        request,
        "store.html",
        {
            "store": store,
            "records": records,
            "years": years,
            "numbers": numbers,
            "claims": claims,
            "headline": headline(store, claims),
            "chart": {"checks": checks, "threshold": thresholds[0] if thresholds else None},
            "offices": offices,
            "nearby": q.nearby_stores(conn, store_id),
            "has_demo": any(r["source_kind"] == "demo" for r in records),
        },
    )


def _office(offices: list[dict[str, Any]], code: str | None) -> dict[str, Any] | None:
    if not offices:
        return None
    return next((o for o in offices if o["code"] == code), offices[0])


@router.get("/stores/{store_id}/report", response_class=HTMLResponse)
def report_form(request: Request, conn: Conn, store_id: str) -> HTMLResponse:
    store = _load_store(conn, store_id)
    offices = q.jurisdiction_for_store(conn, store)
    return render(
        request,
        "report.html",
        {
            "store": store,
            "offices": offices,
            "problems": PROBLEMS,
            "hints": FORM_HINTS,
            "today": date.today().isoformat(),
        },
    )


@router.post("/stores/{store_id}/report", response_class=HTMLResponse)
def report_letter(
    request: Request,
    conn: Conn,
    store_id: str,
    problem: Annotated[str, Form()] = "price",
    office: Annotated[str | None, Form()] = None,
    visit_date: Annotated[date | None, Form()] = None,
    item: Annotated[str | None, Form(max_length=200)] = None,
    shelf_price: Annotated[str | None, Form(max_length=20)] = None,
    charged_price: Annotated[str | None, Form(max_length=20)] = None,
    receipt: Annotated[str | None, Form(max_length=3)] = None,
    details: Annotated[str | None, Form(max_length=1500)] = None,
    name: Annotated[str | None, Form(max_length=120)] = None,
    contact: Annotated[str | None, Form(max_length=200)] = None,
) -> HTMLResponse:
    store = _load_store(conn, store_id)
    offices = q.jurisdiction_for_store(conn, store)
    chosen = _office(offices, office)
    if chosen is None:
        raise HTTPException(404, "No agency on file for this state yet.")
    letter = complaint_letter(
        store,
        chosen,
        {
            "problem": problem,
            "visit_date": visit_date,
            "item": item,
            "shelf_price": shelf_price,
            "charged_price": charged_price,
            "receipt": receipt,
            "details": details,
            "name": name,
            "contact": contact,
        },
        store_url=absolute(request, f"/stores/{store_id}"),
    )
    return render(
        request,
        "report_letter.html",
        {"store": store, "office": chosen, "offices": offices, "letter": letter},
    )


@router.get("/jurisdictions", response_class=HTMLResponse)
def jurisdictions(request: Request, conn: Conn) -> HTMLResponse:
    return render(request, "jurisdictions.html", {"jurisdictions": q.list_jurisdictions(conn)})


@router.get("/jurisdictions/{code}", response_class=HTMLResponse)
def jurisdiction(request: Request, conn: Conn, code: str) -> HTMLResponse:
    office = q.get_jurisdiction(conn, code[:40])
    if office is None:
        raise HTTPException(404)
    stores, total = q.search_stores(conn, state=office["state"], limit=10)
    return render(
        request,
        "jurisdiction.html",
        {
            "office": office,
            "coverage": q.coverage(conn, office["code"]),
            "failures": q.recent_failures(conn, jurisdiction=office["code"], limit=8),
            "stores": stores,
            "store_total": total,
            "type_labels": TYPE_LABELS,
        },
    )


def _default_range(conn: Connection[Any], code: str, types: list[str]) -> tuple[date, date]:
    end = date.today()
    latest = q.latest_record_date(conn, code, types)
    start = latest + timedelta(days=1) if latest else end.replace(year=end.year - 3, day=1)
    return min(start, end), end


@router.get("/records-request", response_class=HTMLResponse)
def records_request_form(
    request: Request, conn: Conn, jurisdiction: Annotated[str | None, Query(max_length=40)] = None
) -> HTMLResponse:
    all_jurisdictions = q.list_jurisdictions(conn)
    selected = next((j for j in all_jurisdictions if j["code"] == (jurisdiction or "").upper()), None)
    types = ["price_verification", "fuel_dispenser", "scale"]
    start, end = _default_range(conn, selected["code"], types) if selected else (None, date.today())
    return render(
        request,
        "records_request.html",
        {
            "jurisdictions": all_jurisdictions,
            "selected": selected,
            "types": types,
            "start": start,
            "end": end,
            "type_labels": TYPE_LABELS,
        },
    )


@router.post("/records-request", response_class=HTMLResponse)
def records_request_letter_page(
    request: Request,
    conn: Conn,
    jurisdiction: Annotated[str, Form(max_length=40)],
    types: Annotated[list[str] | None, Form()] = None,
    start: Annotated[date | None, Form()] = None,
    end: Annotated[date | None, Form()] = None,
    name: Annotated[str | None, Form(max_length=120)] = None,
    organization: Annotated[str | None, Form(max_length=120)] = None,
    email: Annotated[str | None, Form(max_length=200)] = None,
    address: Annotated[str | None, Form(max_length=300)] = None,
) -> HTMLResponse:
    office = q.get_jurisdiction(conn, jurisdiction)
    if office is None:
        raise HTTPException(404)
    chosen = [t for t in (types or []) if t in q.INSPECTION_TYPES] or ["price_verification"]
    default_start, default_end = _default_range(conn, office["code"], chosen)
    start, end = start or default_start, end or default_end
    if start > end:
        start, end = end, start
    letter = records_request_letter(
        office,
        types=chosen,
        start=start,
        end=end,
        requester={"name": name, "organization": organization, "email": email, "address": address},
        template_url=absolute(request, "/downloads/template.csv"),
        site_url=absolute(request, "/"),
    )
    return render(request, "records_request_letter.html", {"office": office, "letter": letter})


@router.get("/data", response_class=HTMLResponse)
def data_page(request: Request, conn: Conn) -> HTMLResponse:
    return render(
        request,
        "data.html",
        {
            "sources": q.list_sources(conn),
            "stats": q.site_stats(conn),
            "jurisdictions": [j for j in q.list_jurisdictions(conn) if j["records"]],
            "type_labels": TYPE_LABELS,
        },
    )


@router.get("/about", response_class=HTMLResponse)
def about(request: Request, conn: Conn) -> HTMLResponse:
    return render(request, "about.html", {"stats": q.site_stats(conn), "status_meta": STATUS_META})


@router.get("/healthz")
def healthz(request: Request, conn: Conn) -> dict[str, Any]:
    conn.execute("SELECT 1")
    return {"status": "ok", **request.app.state.settings.build.as_dict()}


@router.get("/robots.txt", response_class=PlainTextResponse)
def robots() -> str:
    return "User-agent: *\nDisallow: /downloads/\nDisallow: /api/\nAllow: /\n"
