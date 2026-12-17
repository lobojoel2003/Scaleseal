"""Formatting helpers shared by templates, summaries and letters."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

TYPE_LABELS = {
    "price_verification": "Price check",
    "fuel_dispenser": "Fuel pump test",
    "scale": "Scale test",
    "package": "Package check",
    "other": "Inspection",
}
TYPE_PLURALS = {
    "price_verification": "price checks",
    "fuel_dispenser": "fuel pump tests",
    "scale": "scale tests",
    "package": "package checks",
    "other": "inspections",
}
STAGE_LABELS = {
    "initial": "Initial inspection",
    "follow_up": "Follow-up inspection",
    "followup": "Follow-up inspection",
    "reinspection": "Re-inspection",
}
STATUS_META: dict[str, dict[str, str]] = {
    "failing": {
        "label": "Failing",
        "icon": "✕",
        "description": "Failed its most recent price check (or its most recent inspection, if it has no price checks).",
    },
    "mixed": {
        "label": "Mixed record",
        "icon": "!",
        "description": "Passed its most recent price check but failed at least one of its last four.",
    },
    "passing": {
        "label": "Passing",
        "icon": "✓",
        "description": "Passed its recent price checks (or its most recent inspection, if it has no price checks).",
    },
    "unknown": {
        "label": "No pass/fail results",
        "icon": "–",
        "description": "Records on file do not say whether the store passed.",
    },
}
RESULT_META = {
    "pass": {"label": "Passed", "icon": "✓"},
    "fail": {"label": "Failed", "icon": "✕"},
    "unknown": {"label": "Result not stated", "icon": "–"},
}


def fmt_date(value: date | datetime | None, precision: str = "day") -> str:
    if value is None:
        return "—"
    if isinstance(value, datetime):
        value = value.date()
    if precision == "month":
        return value.strftime("%B %Y")
    return f"{value.strftime('%b')} {value.day}, {value.year}"


def fmt_money(value: Decimal | float | int | None) -> str:
    if value is None:
        return "—"
    amount = Decimal(value)
    if amount == amount.to_integral_value():
        return f"${amount:,.0f}"
    return f"${amount:,.2f}"


def fmt_pct(rate: float | Decimal | None) -> str:
    if rate is None:
        return "—"
    pct = float(rate) * 100
    if abs(pct - round(pct)) < 0.05:
        return f"{round(pct):.0f}%"
    return f"{pct:.1f}%"


def fmt_int(value: int | None) -> str:
    return "—" if value is None else f"{value:,}"


def compact(value: int | float | Decimal | None) -> str:
    if value is None:
        return "—"
    number = float(value)
    for threshold, divisor, suffix in ((1e9, 1e9, "B"), (1e6, 1e6, "M"), (1e4, 1e3, "K")):
        if abs(number) >= threshold:
            return f"{number / divisor:.1f}".rstrip("0").rstrip(".") + suffix
    return f"{number:,.0f}"


def overcharge_rate(record: dict[str, Any]) -> float | None:
    items, over = record.get("items_checked"), record.get("overcharges")
    if items and over is not None:
        return over / items
    return None


def type_label(value: str | None) -> str:
    return TYPE_LABELS.get(value or "other", "Inspection")


def stage_label(value: str | None) -> str | None:
    if not value:
        return None
    return STAGE_LABELS.get(value, value.replace("_", " ").capitalize())


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    word = singular if count == 1 else (plural_form or singular + "s")
    return f"{count:,} {word}"
