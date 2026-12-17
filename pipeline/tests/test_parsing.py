from datetime import date
from decimal import Decimal

import pytest

from scaleseal_pipeline.models import InspectionType, Result
from scaleseal_pipeline.parsing import (
    parse_date,
    parse_decimal,
    parse_inspection_type,
    parse_int,
    parse_result,
)


@pytest.mark.parametrize(
    "raw",
    [
        "2026-03-14",
        "3/14/2026",
        "03/14/26",
        "March 14, 2026",
        "Mar. 14, 2026",
        "2026-03-14T09:30:00",
        "2026-03-14 09:30:00",
        "3/14/2026 9:30 AM",
        46095,
        "46095",
        "14-Mar-2026",
    ],
)
def test_parse_date_formats(raw):
    assert parse_date(raw) == date(2026, 3, 14)


def test_parse_date_blank_and_garbage():
    assert parse_date("") is None
    assert parse_date("N/A") is None
    assert parse_date("sometime") is None


def test_parse_numbers():
    assert parse_int("1,204") == 1204
    assert parse_int("12.0") == 12
    assert parse_int(7.0) == 7
    assert parse_int("seven") is None
    assert parse_decimal("$1,665") == Decimal("1665.00")
    assert parse_decimal("(25.50)") == Decimal("-25.50")
    assert parse_decimal("--") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("P", Result.PASS),
        ("Passed", Result.PASS),
        ("In Compliance", Result.PASS),
        ("approved", Result.PASS),
        ("F", Result.FAIL),
        ("REJECTED", Result.FAIL),
        ("Red Tagged", Result.FAIL),
        ("Non-Compliant", Result.FAIL),
        ("Failed - overcharges", Result.FAIL),
        ("pending", Result.UNKNOWN),
        ("", None),
        ("Y", None),
    ],
)
def test_parse_result(raw, expected):
    assert parse_result(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Price Verification", InspectionType.PRICE_VERIFICATION),
        ("SCANNER", InspectionType.PRICE_VERIFICATION),
        ("Retail Motor Fuel Dispenser", InspectionType.FUEL_DISPENSER),
        ("Gas Pump", InspectionType.FUEL_DISPENSER),
        ("Computing Scale", InspectionType.SCALE),
        ("Deli scale", InspectionType.SCALE),
        ("Package checking", InspectionType.PACKAGE),
        ("fuel_dispenser", InspectionType.FUEL_DISPENSER),
        ("Timing device", InspectionType.OTHER),
    ],
)
def test_parse_inspection_type(raw, expected):
    assert parse_inspection_type(raw) == expected
