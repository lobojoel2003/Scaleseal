"""Every SQL query the web app runs. Rows come back as dicts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from psycopg import Connection

STATUSES = ("failing", "mixed", "passing", "unknown")
INSPECTION_TYPES = ("price_verification", "fuel_dispenser", "scale", "package", "other")
RESULTS = ("pass", "fail", "unknown")
RECORD_TYPES = ("inspection", "penalty")

_STORE_COLUMNS = """
    s.id, s.name, s.chain, s.store_number, s.address, s.city, s.state, s.zip, s.county,
    ST_Y(s.geom) AS latitude, ST_X(s.geom) AS longitude, s.geocode_source,
    coalesce(st.status, 'unknown') AS status, st.price_checks, st.price_fails,
    st.recent_price_checks, st.recent_price_fails, st.last_price_result, st.last_price_date,
    st.fines_count, st.fines_total, st.last_inspection_date, st.last_activity, st.record_count
"""


@dataclass(frozen=True)
class BBox:
    west: float
    south: float
    east: float
    north: float

    @classmethod
    def parse(cls, raw: str | None) -> BBox | None:
        if not raw:
            return None
        parts = raw.split(",")
        if len(parts) != 4:
            raise ValueError("bbox must be west,south,east,north")
        west, south, east, north = (float(p) for p in parts)
        if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= north <= 90):
            raise ValueError("bbox out of range")
        return cls(west, south, east, north)


def site_stats(conn: Connection[Any]) -> dict[str, Any]:
    row = conn.execute(
        """
        SELECT
          (SELECT count(*) FROM stores) AS stores,
          (SELECT count(*) FROM inspections WHERE record_type = 'inspection') AS inspections,
          (SELECT count(*) FROM inspections WHERE record_type = 'inspection'
             AND inspection_type = 'price_verification' AND result IN ('pass', 'fail')) AS price_checks,
          (SELECT count(*) FROM inspections WHERE record_type = 'inspection'
             AND inspection_type = 'price_verification' AND result = 'fail') AS price_fails,
          (SELECT count(*) FROM inspections WHERE record_type = 'penalty') AS fines,
          (SELECT coalesce(sum(penalty_amount), 0) FROM inspections WHERE record_type = 'penalty') AS fines_total,
          (SELECT count(DISTINCT jurisdiction_code) FROM inspections) AS jurisdictions,
          (SELECT max(loaded_at) FROM sources) AS last_loaded,
          (SELECT count(*) FROM sources) AS sources,
          (SELECT EXISTS (SELECT 1 FROM sources WHERE kind = 'demo')) AS has_demo,
          (SELECT count(*) FROM store_status WHERE status = 'failing') AS failing_stores
        """
    ).fetchone()
    assert row is not None
    return dict(row)


def map_features(
    conn: Connection[Any], *, bbox: BBox | None = None, status: str | None = None, limit: int = 20000
) -> dict[str, Any]:
    where = ["s.geom IS NOT NULL"]
    params: dict[str, Any] = {"limit": limit}
    if bbox:
        where.append("s.geom && ST_MakeEnvelope(%(w)s, %(s)s, %(e)s, %(n)s, 4326)")
        params.update(w=bbox.west, s=bbox.south, e=bbox.east, n=bbox.north)
    if status:
        where.append("coalesce(st.status, 'unknown') = %(status)s")
        params["status"] = status
    rows = conn.execute(
        f"""
        SELECT s.id, s.name, s.city, s.state, ST_X(s.geom) AS lon, ST_Y(s.geom) AS lat,
               coalesce(st.status, 'unknown') AS status, st.recent_price_checks, st.recent_price_fails,
               st.last_inspection_date
        FROM stores s LEFT JOIN store_status st ON st.store_id = s.id
        WHERE {" AND ".join(where)}
        ORDER BY (coalesce(st.status, 'unknown') = 'failing'), s.id
        LIMIT %(limit)s
        """,
        params,
    ).fetchall()
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": r["id"],
                "geometry": {"type": "Point", "coordinates": [round(r["lon"], 6), round(r["lat"], 6)]},
                "properties": {
                    "id": r["id"],
                    "name": r["name"],
                    "city": r["city"],
                    "state": r["state"],
                    "status": r["status"],
                    "recent_price_checks": r["recent_price_checks"] or 0,
                    "recent_price_fails": r["recent_price_fails"] or 0,
                    "last_inspection_date": r["last_inspection_date"].isoformat()
                    if r["last_inspection_date"]
                    else None,
                },
            }
            for r in rows
        ],
    }


def _search_where(
    q: str | None, state: str | None, status: str | None, chain: str | None, bbox: BBox | None
) -> tuple[list[str], dict[str, Any]]:
    where: list[str] = []
    params: dict[str, Any] = {}
    if q:
        terms = [t for t in re.split(r"\s+", q.lower().strip()) if t][:8]
        if terms:
            where.append("s.search_text ILIKE ALL (%(patterns)s)")
            params["patterns"] = ["%" + t.replace("%", r"\%").replace("_", r"\_") + "%" for t in terms]
            params["q"] = q.lower().strip()
    if state:
        where.append("s.state = %(state)s")
        params["state"] = state.upper()
    if status:
        where.append("coalesce(st.status, 'unknown') = %(status)s")
        params["status"] = status
    if chain:
        where.append("s.chain = %(chain)s")
        params["chain"] = chain
    if bbox:
        where.append("s.geom && ST_MakeEnvelope(%(w)s, %(s)s, %(e)s, %(n)s, 4326)")
        params.update(w=bbox.west, s=bbox.south, e=bbox.east, n=bbox.north)
    return where, params


def search_stores(
    conn: Connection[Any],
    *,
    q: str | None = None,
    state: str | None = None,
    status: str | None = None,
    chain: str | None = None,
    bbox: BBox | None = None,
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[dict[str, Any]], int]:
    where, params = _search_where(q, state, status, chain, bbox)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    order = "similarity(s.search_text, %(q)s) DESC, " if "q" in params else ""
    params.update(limit=limit, offset=offset)
    rows = conn.execute(
        f"""
        SELECT {_STORE_COLUMNS}
        FROM stores s LEFT JOIN store_status st ON st.store_id = s.id
        {clause}
        ORDER BY {order}(coalesce(st.status, 'unknown') = 'failing') DESC, st.last_activity DESC NULLS LAST, s.name
        LIMIT %(limit)s OFFSET %(offset)s
        """,
        params,
    ).fetchall()
    total_row = conn.execute(
        f"SELECT count(*) AS n FROM stores s LEFT JOIN store_status st ON st.store_id = s.id {clause}", params
    ).fetchone()
    return [dict(r) for r in rows], int(total_row["n"] if total_row else 0)


def get_store(conn: Connection[Any], store_id: str) -> dict[str, Any] | None:
    row = conn.execute(
        f"SELECT {_STORE_COLUMNS} FROM stores s LEFT JOIN store_status st ON st.store_id = s.id WHERE s.id = %s",
        (store_id,),
    ).fetchone()
    return dict(row) if row else None


def store_records(conn: Connection[Any], store_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT i.id, i.record_type, i.inspection_date, i.date_precision, i.inspection_type, i.inspection_stage,
               i.result, i.items_checked, i.overcharges, i.undercharges, i.devices_tested, i.devices_rejected,
               i.seal_status, i.penalty_amount, i.notes, i.source_url, i.source_record_id, i.jurisdiction_code,
               src.title AS source_title, src.kind AS source_kind, src.url AS source_document_url,
               src.retrieved_at AS source_retrieved_at, j.agency AS agency
        FROM inspections i
        JOIN sources src ON src.id = i.source_id
        JOIN jurisdictions j ON j.code = i.jurisdiction_code
        WHERE i.store_id = %s
        ORDER BY i.inspection_date DESC, (i.record_type = 'penalty') DESC, i.id DESC
        """,
        (store_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def nearby_stores(conn: Connection[Any], store_id: str, limit: int = 5) -> list[dict[str, Any]]:
    rows = conn.execute(
        f"""
        SELECT {_STORE_COLUMNS},
               ST_DistanceSphere(s.geom, me.geom) / 1609.344 AS miles
        FROM stores me
        JOIN stores s ON s.id <> me.id AND s.geom IS NOT NULL
        LEFT JOIN store_status st ON st.store_id = s.id
        WHERE me.id = %s AND me.geom IS NOT NULL
        ORDER BY s.geom <-> me.geom
        LIMIT %s
        """,
        (store_id, limit),
    ).fetchall()
    return [dict(r) for r in rows]


def jurisdiction_for_store(conn: Connection[Any], store: dict[str, Any]) -> list[dict[str, Any]]:
    """The offices that handle complaints for a store, most local first."""
    rows = conn.execute(
        """
        SELECT * FROM jurisdictions
        WHERE state = %(state)s
          AND (level = 'state' OR (level = 'county' AND lower(county) = lower(coalesce(%(county)s, ''))))
        ORDER BY CASE level WHEN 'city' THEN 0 WHEN 'county' THEN 1 ELSE 2 END
        """,
        {"state": store["state"], "county": store.get("county")},
    ).fetchall()
    return [dict(r) for r in rows]


def list_jurisdictions(conn: Connection[Any]) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT j.*, coalesce(c.records, 0) AS records, coalesce(c.stores, 0) AS stores,
               c.first_date, c.last_date, c.last_loaded
        FROM jurisdictions j
        LEFT JOIN (
            SELECT i.jurisdiction_code, count(*) AS records, count(DISTINCT i.store_id) AS stores,
                   min(i.inspection_date) AS first_date, max(i.inspection_date) AS last_date,
                   max(i.loaded_at) AS last_loaded
            FROM inspections i GROUP BY i.jurisdiction_code
        ) c ON c.jurisdiction_code = j.code
        ORDER BY (coalesce(c.records, 0) > 0) DESC, j.state, j.level DESC, j.name
        """
    ).fetchall()
    return [dict(r) for r in rows]


def get_jurisdiction(conn: Connection[Any], code: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM jurisdictions WHERE code = %s", (code.upper(),)).fetchone()
    return dict(row) if row else None


def coverage(conn: Connection[Any], code: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT inspection_type, record_type, count(*) AS records, count(DISTINCT store_id) AS stores,
               min(inspection_date) AS first_date, max(inspection_date) AS last_date,
               count(*) FILTER (WHERE result = 'fail') AS fails,
               count(DISTINCT source_id) AS sources
        FROM inspections WHERE jurisdiction_code = %s
        GROUP BY inspection_type, record_type
        ORDER BY record_type, inspection_type
        """,
        (code.upper(),),
    ).fetchall()
    return [dict(r) for r in rows]


def latest_record_date(conn: Connection[Any], code: str, types: list[str]) -> date | None:
    row = conn.execute(
        "SELECT max(inspection_date) AS d FROM inspections WHERE jurisdiction_code = %s AND inspection_type = ANY(%s)",
        (code.upper(), types),
    ).fetchone()
    return row["d"] if row else None


def recent_failures(conn: Connection[Any], *, jurisdiction: str | None = None, limit: int = 8) -> list[dict[str, Any]]:
    params: dict[str, Any] = {"limit": limit}
    extra = ""
    if jurisdiction:
        extra = "AND i.jurisdiction_code = %(j)s"
        params["j"] = jurisdiction.upper()
    rows = conn.execute(
        f"""
        SELECT i.id, i.inspection_date, i.date_precision, i.inspection_type, i.items_checked, i.overcharges,
               i.devices_tested, i.devices_rejected, s.id AS store_id, s.name, s.city, s.state
        FROM inspections i JOIN stores s ON s.id = i.store_id
        WHERE i.record_type = 'inspection' AND i.result = 'fail' {extra}
        ORDER BY i.inspection_date DESC, i.id DESC
        LIMIT %(limit)s
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def list_sources(conn: Connection[Any]) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT src.id, src.source_key, src.adapter, src.kind, src.jurisdiction_code, src.title, src.url,
               src.content_sha256, src.retrieved_at, src.loaded_at, src.warning_count,
               (SELECT count(*) FROM inspections i WHERE i.source_id = src.id) AS records
        FROM sources src ORDER BY src.loaded_at DESC, src.id DESC
        """
    ).fetchall()
    return [dict(r) for r in rows]


def list_inspections(
    conn: Connection[Any],
    *,
    jurisdiction: str | None = None,
    state: str | None = None,
    store_id: str | None = None,
    inspection_type: str | None = None,
    result: str | None = None,
    record_type: str | None = None,
    since: date | None = None,
    until: date | None = None,
    after_id: int | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    where, params = _inspection_filters(
        jurisdiction, state, store_id, inspection_type, result, record_type, since, until
    )
    if after_id is not None:
        where.append("i.id > %(after_id)s")
        params["after_id"] = after_id
    params["limit"] = limit
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    rows = conn.execute(
        f"SELECT {INSPECTION_EXPORT_COLUMNS} {INSPECTION_EXPORT_FROM} {clause} ORDER BY i.id LIMIT %(limit)s",
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def _inspection_filters(
    jurisdiction: str | None,
    state: str | None,
    store_id: str | None,
    inspection_type: str | None,
    result: str | None,
    record_type: str | None,
    since: date | None,
    until: date | None,
) -> tuple[list[str], dict[str, Any]]:
    where: list[str] = []
    params: dict[str, Any] = {}
    for column, value, key in (
        ("i.jurisdiction_code", jurisdiction.upper() if jurisdiction else None, "jurisdiction"),
        ("s.state", state.upper() if state else None, "state"),
        ("i.store_id", store_id, "store_id"),
        ("i.inspection_type", inspection_type, "inspection_type"),
        ("i.result", result, "result"),
        ("i.record_type", record_type, "record_type"),
    ):
        if value:
            where.append(f"{column} = %({key})s")
            params[key] = value
    if since:
        where.append("i.inspection_date >= %(since)s")
        params["since"] = since
    if until:
        where.append("i.inspection_date <= %(until)s")
        params["until"] = until
    return where, params


INSPECTION_EXPORT_COLUMNS = """
    i.id, i.store_id, s.name AS store_name, s.chain, s.store_number, s.address, s.city, s.state, s.zip, s.county,
    ST_Y(s.geom) AS latitude, ST_X(s.geom) AS longitude,
    i.jurisdiction_code, i.record_type, i.inspection_date, i.date_precision, i.inspection_type,
    i.inspection_stage, i.result, i.items_checked, i.overcharges, i.undercharges,
    round(i.overcharges::numeric / nullif(i.items_checked, 0), 4) AS overcharge_rate,
    i.devices_tested, i.devices_rejected, i.seal_status, i.penalty_amount, i.notes, i.source_url,
    i.source_record_id, src.title AS source_title, src.kind AS source_kind
"""
INSPECTION_EXPORT_FROM = (
    "FROM inspections i JOIN stores s ON s.id = i.store_id JOIN sources src ON src.id = i.source_id"
)

STORE_EXPORT_COLUMNS = """
    s.id, s.name, s.chain, s.store_number, s.address, s.city, s.state, s.zip, s.county,
    ST_Y(s.geom) AS latitude, ST_X(s.geom) AS longitude, coalesce(st.status, 'unknown') AS status,
    st.price_checks, st.price_fails, st.recent_price_checks, st.recent_price_fails, st.fines_count,
    st.fines_total, st.last_inspection_date
"""


def inspections_export_query(**filters: Any) -> tuple[str, dict[str, Any]]:
    where, params = _inspection_filters(
        filters.get("jurisdiction"),
        filters.get("state"),
        filters.get("store_id"),
        filters.get("inspection_type"),
        filters.get("result"),
        filters.get("record_type"),
        filters.get("since"),
        filters.get("until"),
    )
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    return (
        f"SELECT {INSPECTION_EXPORT_COLUMNS} {INSPECTION_EXPORT_FROM} {clause} ORDER BY i.inspection_date, i.id",
        params,
    )


def stores_export_query(*, state: str | None = None, status: str | None = None) -> tuple[str, dict[str, Any]]:
    where, params = _search_where(None, state, status, None, None)
    clause = ("WHERE " + " AND ".join(where)) if where else ""
    return (
        f"SELECT {STORE_EXPORT_COLUMNS} FROM stores s LEFT JOIN store_status st ON st.store_id = s.id {clause} "
        "ORDER BY s.state, s.city, s.name",
        params,
    )


def chains(conn: Connection[Any]) -> list[str]:
    return [
        r["chain"] for r in conn.execute("SELECT DISTINCT chain FROM stores WHERE chain IS NOT NULL ORDER BY chain")
    ]
