from datetime import date
from decimal import Decimal

import httpx

from scaleseal_pipeline.adapters.base import SourceDocument
from scaleseal_pipeline.adapters.nc_ncda import (
    NcPriceScanningAdapter,
    parse_inspection_sentence,
    parse_store_head,
)
from scaleseal_pipeline.models import DatePrecision, RecordType, Result

URL = "https://www.ncagr.gov/news/press-releases/2026/07/21/11-stores-pay-fines-price-scanning-errors"


def parse_fixture(fixtures):
    content = (fixtures / "nc_release_synthetic.html").read_bytes()
    return NcPriceScanningAdapter().parse(SourceDocument(url=URL, title="release", content=content))


def test_parses_every_store_paragraph(fixtures):
    report = parse_fixture(fixtures)
    assert report.warnings == []
    penalties = [r for r in report.records if r.record_type is RecordType.PENALTY]
    assert [(p.store.name, p.penalty_amount) for p in penalties] == [
        ("Bluebird Market #101", Decimal("1665.00")),
        ("Corner Pantry #42", Decimal("990.00")),
        ("Thrift Lane #7", Decimal("2435.00")),
    ]
    assert all(p.inspection_date == date(2026, 7, 21) for p in penalties)


def test_store_details_and_counties(fixtures):
    report = parse_fixture(fixtures)
    stores = {r.store.name: r.store for r in report.records}
    bluebird = stores["Bluebird Market #101"]
    assert (bluebird.address, bluebird.city, bluebird.county, bluebird.state) == (
        "123 S. Main St.",
        "Graham",
        "Alamance",
        "NC",
    )
    assert bluebird.store_number == "101"
    pantry = stores["Corner Pantry #42"]
    assert (pantry.address, pantry.city, pantry.county) == ("4500 Oak Ridge Road", "Raleigh", "Wake")
    thrift = stores["Thrift Lane #7"]
    assert (thrift.address, thrift.city, thrift.county) == ("77 Elm St.", "Lumberton", "Robeson")


def test_inspections_carry_counts_months_and_results(fixtures):
    report = parse_fixture(fixtures)
    inspections = [r for r in report.records if r.record_type is RecordType.INSPECTION]
    summary = [
        (r.store.name.split(" #")[0], r.inspection_date, r.inspection_stage, r.items_checked, r.overcharges, r.result)
        for r in inspections
    ]
    assert summary == [
        ("Bluebird Market", date(2026, 3, 1), "initial", 50, 4, Result.FAIL),
        ("Bluebird Market", date(2026, 5, 1), "follow_up", 50, 3, Result.FAIL),
        ("Bluebird Market", date(2026, 6, 1), "follow_up", None, None, Result.PASS),
        ("Corner Pantry", date(2025, 11, 1), "initial", 50, 7, Result.FAIL),
        ("Corner Pantry", date(2026, 1, 1), "follow_up", 50, 5, Result.FAIL),
        ("Thrift Lane", date(2026, 4, 1), "initial", None, None, Result.FAIL),
        ("Thrift Lane", date(2026, 5, 1), "follow_up", 50, 2, Result.FAIL),
    ]
    assert all(r.date_precision is DatePrecision.MONTH for r in inspections)
    assert inspections[-1].undercharges == 1
    assert all(r.validate() == [] for r in report.records)


def test_records_link_to_the_store_in_the_release(fixtures):
    report = parse_fixture(fixtures)
    assert report.records[0].source_url == URL + "#:~:text=Bluebird%20Market%20%23101"
    ids = [r.source_record_id for r in report.records]
    assert len(ids) == len(set(ids))
    assert ids[0].startswith("11-stores-pay-fines-price-scanning-errors:bluebird-market-101")


def test_store_head_variants():
    assert parse_store_head("Food Lion #1234, 1 Main St. in Cary,") == {
        "name": "Food Lion #1234",
        "address": "1 Main St.",
        "city": "Cary",
    }
    assert parse_store_head("The Dollar Tree #9 located at 5 Elm Ave. in Apex") == {
        "name": "Dollar Tree #9",
        "address": "5 Elm Ave.",
        "city": "Apex",
    }
    assert parse_store_head("Family Dollar #7 in Wilson") == {
        "name": "Family Dollar #7",
        "address": None,
        "city": "Wilson",
    }


def test_inspection_sentence_year_rollover_and_words():
    published = date(2026, 2, 10)
    found = parse_inspection_sentence(
        "An initial inspection in December found twelve overcharges out of 300 items.", published
    )
    assert found is not None
    assert found["date"] == date(2025, 12, 1)
    assert (found["items"], found["overcharges"], found["result"]) == (300, 12, Result.FAIL)
    assert parse_inspection_sentence("The store paid $500 in March.", published) is None
    assert parse_inspection_sentence("Inspectors visit stores unannounced.", published) is None


def test_release_without_store_entries_warns():
    html = b"<html><head><meta property='article:published_time' content='2026-01-05'></head><body><p>Nothing</p></body></html>"
    report = NcPriceScanningAdapter().parse(SourceDocument(url=URL, title="x", content=html))
    assert report.records == []
    assert "format may have changed" in report.warnings[-1]


def test_discover_finds_release_links_and_keeps_seeds():
    index = """<html><body>
      <a href="/news/press-releases/2026/04/20/stores-pay-fines-price-scanning-errors">Stores pay fines for price-scanning errors</a>
      <a href="/news/press-releases/2026/04/21/strawberry-season">Strawberries</a>
    </body></html>"""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=index)

    with httpx.Client(transport=httpx.MockTransport(handler), base_url="https://www.ncagr.gov") as client:
        urls = NcPriceScanningAdapter(index_url="https://www.ncagr.gov/news/press-releases").discover(client)
    assert urls[0].endswith("19-stores-pay-fines-price-scanning-errors")
    assert "https://www.ncagr.gov/news/press-releases/2026/04/20/stores-pay-fines-price-scanning-errors" in urls
    assert not any("strawberry" in u for u in urls)
