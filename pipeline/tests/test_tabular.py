import io
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook

from scaleseal_pipeline.adapters.base import SourceDocument
from scaleseal_pipeline.adapters.tabular import TabularAdapter, TabularMapping
from scaleseal_pipeline.models import InspectionType, RecordType, Result

MESSY_CSV = (Path(__file__).parent / "fixtures" / "messy_records_request.csv").read_text()


def doc(content, name="file.csv"):
    return SourceDocument(url="https://example.org/" + name, title=name, content=content)


def test_auto_mapping_reads_a_messy_records_request_csv():
    adapter = TabularAdapter(mapping=TabularMapping(jurisdiction="AZ", state="AZ"))
    report = adapter.parse(doc(MESSY_CSV.encode()))
    assert report.warnings == []
    assert len(report.records) == 4  # three inspections + one penalty
    pump, scale, price, penalty = report.records
    assert pump.inspection_type is InspectionType.FUEL_DISPENSER
    assert pump.result is Result.FAIL
    assert (pump.devices_tested, pump.devices_rejected) == (12, 1)
    assert pump.inspection_date == date(2026, 1, 15)
    assert pump.store.state == "AZ" and pump.store.zip == "85004"
    assert pump.store.chain is None and pump.store.store_number == "12"
    assert scale.result is Result.PASS and scale.inspection_type is InspectionType.SCALE
    assert price.inspection_type is InspectionType.PRICE_VERIFICATION and price.result is Result.FAIL
    assert penalty.record_type is RecordType.PENALTY and penalty.penalty_amount == Decimal("500.00")
    assert penalty.source_record_id == price.source_record_id + "-penalty"
    assert price.source_url == "https://example.org/file.csv"
    # ids are stable hashes of the row
    again = adapter.parse(doc(MESSY_CSV.encode()))
    assert [r.source_record_id for r in again.records] == [r.source_record_id for r in report.records]


def test_explicit_mapping_and_value_tables():
    csv_text = "Firm,Addr,Town,When,Kind,Outcome,Lot,Over,Under,Ref\nX Mart,1 A St,Graham,2026-05-02,PV,1,50,3,0,R-9\n"
    mapping = TabularMapping.from_dict(
        {
            "jurisdiction": "NC",
            "state": "NC",
            "columns": {
                "store_name": "Firm",
                "address": "Addr",
                "city": "Town",
                "inspection_date": "When",
                "inspection_type": "Kind",
                "result": "Outcome",
                "items_checked": "Lot",
                "overcharges": "Over",
                "undercharges": "Under",
                "source_record_id": "Ref",
            },
            "values": {"result": {"1": "fail", "0": "pass"}, "inspection_type": {"PV": "price_verification"}},
            "source_url": "https://agency.example/inspections/{id}",
        }
    )
    report = TabularAdapter(mapping=mapping).parse(doc(csv_text.encode()))
    (record,) = report.records
    assert record.result is Result.FAIL
    assert record.inspection_type is InspectionType.PRICE_VERIFICATION
    assert record.source_record_id == "R-9"
    assert record.source_url == "https://agency.example/inspections/R-9"


def test_threshold_derives_price_results_when_configured():
    csv_text = "Store,Date,Items Checked,Overcharges\nA,2026-01-01,50,2\nB,2026-01-01,50,1\n"
    mapping = TabularMapping(jurisdiction="NC", state="NC", price_fail_threshold=0.02)
    report = TabularAdapter(mapping=mapping).parse(doc(csv_text.encode()))
    assert [r.result for r in report.records] == [Result.FAIL, Result.PASS]
    assert report.records[0].raw["_result_derived_from"] == "overcharge_threshold"


def test_mapping_errors_are_clear():
    with pytest.raises(ValueError, match="no such column"):
        TabularMapping(jurisdiction="NC", columns={"store_name": "Nope"}).resolve(["Store"])
    with pytest.raises(ValueError, match="unknown canonical field"):
        TabularMapping(jurisdiction="NC", columns={"colour": "Store"}).resolve(["Store"])
    with pytest.raises(ValueError, match="unknown mapping keys"):
        TabularMapping.from_dict({"jurisdiction": "NC", "colums": {}})


def test_missing_core_columns_produce_warnings_not_crashes():
    report = TabularAdapter(mapping=TabularMapping(jurisdiction="NC", state="NC")).parse(doc(b"foo,bar\n1,2\n"))
    assert report.records == []
    assert "no store name column" in report.warnings[0]


def test_bad_rows_are_skipped_with_row_numbers():
    csv_text = "Store,Date,Result\nA,2026-01-01,pass\nB,someday,pass\n"
    report = TabularAdapter(mapping=TabularMapping(jurisdiction="NC", state="NC")).parse(doc(csv_text.encode()))
    assert len(report.records) == 1
    assert report.warnings == ["row 2: unreadable inspection date 'someday'"]


def test_xlsx_with_title_rows():
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Wisconsin DATCP export"])
    sheet.append([])
    sheet.append(
        ["Establishment", "Street Address", "City", "State", "ZIP Code", "Inspection Date", "Inspection Type", "Result"]
    )
    sheet.append(["Fictional Foods", "5 Lake St", "Madison", "WI", 53703, date(2026, 4, 9), "Scales", "PASS"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    report = TabularAdapter(mapping=TabularMapping(jurisdiction="WI")).parse(doc(buffer.getvalue(), "f.xlsx"))
    (record,) = report.records
    assert record.store.zip == "53703"
    assert record.inspection_date == date(2026, 4, 9)
    assert record.inspection_type is InspectionType.SCALE
    assert record.result is Result.PASS
