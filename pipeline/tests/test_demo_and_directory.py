import io

from scaleseal_pipeline.canonical import read_csv, write_csv
from scaleseal_pipeline.cli import demo_csv_text
from scaleseal_pipeline.demo import generate
from scaleseal_pipeline.directory import load_catalog, load_jurisdictions
from scaleseal_pipeline.models import RecordType, Result
from scaleseal_pipeline.normalize import STATE_NAMES


def test_demo_is_deterministic_and_valid():
    first, second = generate(), generate()
    assert [r.source_record_id for r in first] == [r.source_record_id for r in second]
    assert all(r.validate() == [] for r in first)
    assert all(r.store.name for r in first)


def test_bundled_demo_csv_matches_the_generator():
    buffer = io.StringIO()
    write_csv(generate(), buffer)
    assert buffer.getvalue() == demo_csv_text(), (
        "run `scaleseal demo --write pipeline/src/scaleseal_pipeline/data/demo-inspections.csv`"
    )
    result = read_csv(io.StringIO(demo_csv_text()))
    assert result.errors == []


def test_demo_showcase_store_failed_three_of_last_four():
    showcase = [r for r in generate() if r.source_record_id.startswith("demo-nc-000-")]
    checks = sorted((r for r in showcase if r.record_type is RecordType.INSPECTION), key=lambda r: r.inspection_date)
    assert [r.result for r in checks[-4:]].count(Result.FAIL) == 3
    assert sum(1 for r in showcase if r.record_type is RecordType.PENALTY) == 2


def test_directory_covers_every_state_with_a_records_law():
    entries = load_jurisdictions()
    states = {e["code"] for e in entries if e["level"] == "state"}
    assert states == set(STATE_NAMES) - {"PR"}
    assert all(e["records_law_name"] and e["records_law_citation"] for e in entries)
    assert next(e for e in entries if e["code"] == "NC")["price_check_threshold"] == 0.02


def test_catalog_entries_build_adapters():
    jurisdictions = {e["code"] for e in load_jurisdictions()}
    for source in load_catalog():
        assert source.jurisdiction in jurisdictions
        assert source.status in {"verified", "unverified"}
        source.build()
