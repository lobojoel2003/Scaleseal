"""Tolerant value parsers shared by adapters.

Agency spreadsheets are messy: dates come as ``3/14/26``, ``2026-03-14``,
``March 14, 2026`` or Excel serial numbers; counts come as ``"1,204"``;
results come as ``P``, ``Pass``, ``Approved`` or ``Rejected``. These helpers
turn all of that into canonical values, or ``None`` when a value is blank.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .models import InspectionType, Result

MONTHS = {
    m: i
    for i, names in enumerate(
        [
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
            ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
            ("september", "sep", "sept"), ("october", "oct"), ("november", "nov"), ("december", "dec"),
        ],
        start=1,
    )
    for m in names
}  # fmt: skip

_BLANKS = {"", "-", "--", "n/a", "na", "none", "null", "nan", "not applicable"}
_EXCEL_EPOCH = date(1899, 12, 30)


def is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and value.strip().lower() in _BLANKS)


def parse_date(value: object) -> date | None:
    """Parse the date formats agencies actually use."""
    if is_blank(value):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, (int, float)) and 20000 < float(value) < 80000:
        return _EXCEL_EPOCH + timedelta(days=int(value))
    text = str(value).strip()
    text = re.sub(r"\s+(?:AM|PM)$", "", text, flags=re.I)
    text = re.sub(r"[T ]\d{1,2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?$", "", text)
    for fmt in (
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%m/%d/%Y",
        "%m-%d-%Y",
        "%m/%d/%y",
        "%m-%d-%y",
        "%Y%m%d",
        "%d-%b-%Y",
        "%d-%b-%y",
    ):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    match = re.match(r"^([A-Za-z]+)\.?\s+(\d{1,2}),?\s+(\d{4})$", text)
    if match and match.group(1).lower() in MONTHS:
        return date(int(match.group(3)), MONTHS[match.group(1).lower()], int(match.group(2)))
    if re.fullmatch(r"\d{5}(\.0+)?", text):
        return parse_date(float(text))
    return None


def parse_int(value: object) -> int | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return round(value)
    text = str(value).strip().replace(",", "")
    match = re.fullmatch(r"(-?\d+)(?:\.0+)?", text)
    return int(match.group(1)) if match else None


def parse_decimal(value: object) -> Decimal | None:
    if is_blank(value):
        return None
    if isinstance(value, Decimal):
        return value
    text = str(value).strip().replace(",", "").replace("$", "")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    try:
        return Decimal(text).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_float(value: object) -> float | None:
    if is_blank(value):
        return None
    try:
        return float(str(value).strip())
    except ValueError:
        return None


_PASS_WORDS = {
    "pass", "passed", "p", "ok", "compliant", "in compliance", "approved", "approve",
    "satisfactory", "sat", "acceptable", "accepted", "complies", "sealed", "no violations",
    "no violation", "within tolerance",
}  # fmt: skip
_FAIL_WORDS = {
    "fail", "failed", "f", "non-compliant", "noncompliant", "non compliant", "not in compliance",
    "out of compliance", "rejected", "reject", "rej", "red tag", "red tagged", "red-tagged",
    "condemned", "unsatisfactory", "unsat", "violation", "violations",
    "out of tolerance", "stop sale", "stop-use", "stop use", "order issued",
}  # fmt: skip


def parse_result(value: object) -> Result | None:
    if is_blank(value):
        return None
    text = re.sub(r"\s+", " ", str(value).strip().lower())
    if text in _PASS_WORDS:
        return Result.PASS
    if text in _FAIL_WORDS:
        return Result.FAIL
    if text in {"unknown", "u", "pending", "incomplete"}:
        return Result.UNKNOWN
    if re.search(r"\b(fail|reject|non.?complian|violation|red.?tag|condemn|out of tolerance)", text):
        return Result.FAIL
    if re.search(r"\b(pass|complian|approv|satisfactor)", text):
        return Result.PASS
    return None


_TYPE_PATTERNS: list[tuple[InspectionType, re.Pattern[str]]] = [
    (InspectionType.PRICE_VERIFICATION, re.compile(r"price|scanner|scanning|\bpos\b|point.of.sale|upc|checkout|register|\bpv\b")),
    (InspectionType.FUEL_DISPENSER, re.compile(r"fuel|pump|gas(oline)?\b|diesel|dispens|\brmfd\b|motor fuel|e85|kerosene")),
    (InspectionType.SCALE, re.compile(r"scale|weigh|balance|\bdeli\b|counter|platform|hopper|\bvts\b|vehicle tank")),
    (InspectionType.PACKAGE, re.compile(r"package|net content|net quantity|pkg")),
]  # fmt: skip


def parse_inspection_type(value: object) -> InspectionType | None:
    if is_blank(value):
        return None
    text = str(value).strip().lower()
    try:
        return InspectionType(text)
    except ValueError:
        pass
    for kind, pattern in _TYPE_PATTERNS:
        if pattern.search(text):
            return kind
    return InspectionType.OTHER


def month_number(name: str) -> int | None:
    return MONTHS.get(name.strip(". ").lower())
