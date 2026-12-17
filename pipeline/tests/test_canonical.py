import io
from datetime import date
from decimal import Decimal

import pytest

from scaleseal_pipeline.canonical import (
    COLUMNS,
    CanonicalFormatError,
    read_csv,
    template_csv,
    write_csv,
)
from scaleseal_pipeline.models import DatePrecision, InspectionType, Record, RecordType, Result, StoreRef


def make_record(**overrides):
    base = {
        "record_type": RecordType.INSPECTION,
        "source_record_id": "A-1",
        "jurisdiction": "NC",
        "store": StoreRef(
            name="Bluebird Market #101",
            state="NC",
            address="123 S Main St",
            city="Graham",
            zip="27253",
            latitude=36.07,
            longitude=-79.4,
        ),
        "inspection_date": date(2026, 3, 1),
        "date_precision": DatePrecision.MONTH,
        "inspection_type": InspectionType.PRICE_VERIFICATION,
        "result": Result.FAIL,
        "items_checked": 50,
        "overcharges": 4,
        "undercharges": 1,
        "source_url": "https://example.org/release#store",
    }
    base.update(overrides)
    return Record(**base)


def test_template_has_every_column():
    assert template_csv().strip().split(",") == COLUMNS


def test_round_trip():
    records = [
        make_record(),
        make_record(
            record_type=RecordType.PENALTY,
            source_record_id="A-1-penalty",
            penalty_amount=Decimal("1665"),
            date_precision=DatePrecision.DAY,
            inspection_date=date(2026, 7, 21),
            items_checked=None,
            overcharges=None,
            undercharges=None,
        ),
    ]
    buffer = io.StringIO()
    assert write_csv(records, buffer) == 2
    buffer.seek(0)
    result = read_csv(buffer)
    assert result.errors == []
    assert [r.source_record_id for r in result.records] == ["A-1", "A-1-penalty"]
    first = result.records[0]
    assert first.overcharge_rate == pytest.approx(0.08)
    assert first.error_rate == pytest.approx(0.10)
    assert first.store.latitude == pytest.approx(36.07)
    assert result.records[1].penalty_amount == Decimal("1665.00")


def test_missing_required_columns_is_a_format_error():
    with pytest.raises(CanonicalFormatError, match="missing columns"):
        read_csv(io.StringIO("store_name,state\nX,NC\n"))


def test_row_problems_are_reported_with_line_numbers():
    header = ",".join(COLUMNS)
    good = make_record()
    buffer = io.StringIO()
    write_csv([good], buffer)
    rows = buffer.getvalue().splitlines()
    bad_rows = [
        rows[1].replace(",price_verification,", ",laser_check,"),
        rows[1].replace("A-1", "A-2").replace(",50,4,1,", ",5,4,3,"),
        rows[1].replace("A-1", "A-3").replace(",NC,27253", ",Narnia,27253"),
        rows[1],  # duplicate id
    ]
    text = "\n".join([header, rows[1], *bad_rows]) + "\n"
    result = read_csv(io.StringIO(text))
    assert len(result.records) == 1
    messages = [str(e) for e in result.errors]
    assert messages[0].startswith("row 3:") and "inspection_type must be one of" in messages[0]
    assert "exceed items_checked" in messages[1]
    assert "not a US state" in messages[2]
    assert "duplicate source_record_id" in messages[3]


def test_month_precision_snaps_to_first_of_month():
    buffer = io.StringIO()
    write_csv([make_record()], buffer)
    text = buffer.getvalue().replace("2026-03-01", "2026-03-17")
    result = read_csv(io.StringIO(text))
    assert result.records[0].inspection_date == date(2026, 3, 1)


def test_validate_catches_inconsistent_records():
    record = make_record(devices_tested=2, devices_rejected=3)
    assert "devices_rejected exceeds devices_tested" in record.validate()
    record = make_record(record_type=RecordType.PENALTY, penalty_amount=None)
    assert "penalty records need penalty_amount" in record.validate()
    record = make_record(store=StoreRef(name="X", state="NC", latitude=1.0))
    assert "latitude and longitude must be given together" in record.validate()
