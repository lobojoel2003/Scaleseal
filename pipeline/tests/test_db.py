from datetime import date
from decimal import Decimal

import httpx
import pytest

from scaleseal_pipeline.adapters.base import SourceDocument
from scaleseal_pipeline.db import load_records, migrate, remove_source
from scaleseal_pipeline.geocode import geocode_missing
from scaleseal_pipeline.models import InspectionType, Record, RecordType, Result, StoreRef

pytestmark = pytest.mark.db


def record(rid, when, result, *, address="12 West Main Street", name="DOLLAR GENERAL #1", **extra):
    return Record(
        record_type=extra.pop("record_type", RecordType.INSPECTION),
        source_record_id=rid,
        jurisdiction="NC",
        store=StoreRef(name=name, state="NC", address=address, city="Graham", zip="27253"),
        inspection_date=when,
        inspection_type=extra.pop("inspection_type", InspectionType.PRICE_VERIFICATION),
        result=result,
        **extra,
    )


def document(content=b"x", kind="published"):
    return SourceDocument(url="https://example.org/doc", title="doc", content=content, kind=kind)


def test_migrate_is_idempotent(conn):
    assert migrate(conn) == []


def test_load_matches_stores_across_sources_and_updates_in_place(conn):
    first = [
        record("r1", date(2026, 1, 5), Result.FAIL, items_checked=50, overcharges=4),
        record("r2", date(2026, 3, 5), Result.FAIL, items_checked=50, overcharges=3),
    ]
    stats = load_records(conn, source_key="test", adapter_key="test", document=document(), records=first)
    assert (stats.inserted, stats.updated, stats.stores_created) == (2, 0, 1)

    second = [
        record("r2", date(2026, 3, 5), Result.FAIL, items_checked=50, overcharges=3),
        record(
            "r3",
            date(2026, 5, 5),
            Result.PASS,
            address="12 W Main St",
            name="Dollar General Store 0001",
            items_checked=50,
            overcharges=0,
        ),
        record("r4", date(2026, 6, 1), Result.FAIL, record_type=RecordType.PENALTY, penalty_amount=Decimal("990")),
    ]
    stats = load_records(conn, source_key="test", adapter_key="test", document=document(b"y"), records=second)
    assert (stats.inserted, stats.updated, stats.stores_created) == (2, 1, 0)

    (count,) = conn.execute("SELECT count(*) FROM stores").fetchone()
    assert count == 1
    row = conn.execute(
        "SELECT price_checks, price_fails, recent_price_checks, recent_price_fails, last_price_result, "
        "fines_count, fines_total, status FROM store_status"
    ).fetchone()
    assert row == (3, 2, 3, 2, "pass", 1, Decimal("990.00"), "mixed")
    (name,) = conn.execute("SELECT name FROM stores").fetchone()
    assert name == "Dollar General #1"


def test_unknown_jurisdiction_is_rejected(conn):
    bad = record("r1", date(2026, 1, 5), Result.PASS)
    bad.jurisdiction = "ZZ"
    with pytest.raises(ValueError, match="unknown jurisdiction"):
        load_records(conn, source_key="t", adapter_key="t", document=document(), records=[bad])


def test_coordinates_from_source_and_remove_source(conn):
    rec = record("r1", date(2026, 1, 5), Result.PASS)
    rec.store.latitude, rec.store.longitude = 36.07, -79.4
    stats = load_records(conn, source_key="t", adapter_key="t", document=document(), records=[rec])
    lat, lon, how = conn.execute("SELECT ST_Y(geom), ST_X(geom), geocode_source FROM stores").fetchone()
    assert (round(lat, 2), round(lon, 2), how) == (36.07, -79.4, "source")
    assert remove_source(conn, stats.source_id) == 1
    assert conn.execute("SELECT count(*) FROM stores").fetchone() == (0,)


def test_geocode_missing_uses_the_census_geocoder_and_caches(conn):
    load_records(
        conn,
        source_key="t",
        adapter_key="t",
        document=document(),
        records=[record("r1", date(2026, 1, 5), Result.PASS)],
    )
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.params["address"])
        return httpx.Response(
            200,
            json={
                "result": {
                    "addressMatches": [
                        {"matchedAddress": "12 W MAIN ST, GRAHAM, NC, 27253", "coordinates": {"x": -79.40, "y": 36.07}}
                    ]
                }
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        stats = geocode_missing(conn, client, pause=0)
    assert (stats.attempted, stats.matched) == (1, 1)
    assert calls == ["12 West Main Street, Graham, NC 27253"]
    assert conn.execute("SELECT geocode_source FROM stores").fetchone() == ("census",)
    assert conn.execute("SELECT count(*) FROM geocode_cache").fetchone() == (1,)
