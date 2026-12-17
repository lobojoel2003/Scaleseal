"""The canonical record model every adapter produces.

One :class:`Record` is one event in a store's history: an inspection (a
price check, a fuel-pump test, a scale test, a package check) or a penalty
(a fine an agency imposed). Records always carry enough store information to
match them to a store, and a link back to the public source they came from.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any


class RecordType(enum.StrEnum):
    INSPECTION = "inspection"
    PENALTY = "penalty"


class InspectionType(enum.StrEnum):
    PRICE_VERIFICATION = "price_verification"
    FUEL_DISPENSER = "fuel_dispenser"
    SCALE = "scale"
    PACKAGE = "package"
    OTHER = "other"

    @property
    def label(self) -> str:
        return INSPECTION_TYPE_LABELS[self]


INSPECTION_TYPE_LABELS: dict[InspectionType, str] = {
    InspectionType.PRICE_VERIFICATION: "Price check",
    InspectionType.FUEL_DISPENSER: "Fuel pump test",
    InspectionType.SCALE: "Scale test",
    InspectionType.PACKAGE: "Package check",
    InspectionType.OTHER: "Inspection",
}


class Result(enum.StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"


class DatePrecision(enum.StrEnum):
    """How precisely the source states the event date.

    Some agencies (North Carolina's quarterly releases, for example) give
    only the month of an inspection. Scaleseal stores the first of the month
    and remembers that only the month is known, so the UI never invents a day.
    """

    DAY = "day"
    MONTH = "month"


class SourceKind(enum.StrEnum):
    PUBLISHED = "published"
    RECORDS_REQUEST = "records_request"
    DEMO = "demo"


@dataclass(slots=True)
class StoreRef:
    """Store details as one source states them."""

    name: str
    state: str
    address: str | None = None
    city: str | None = None
    zip: str | None = None
    county: str | None = None
    store_number: str | None = None
    chain: str | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass(slots=True)
class Record:
    """One inspection or penalty, in canonical form."""

    record_type: RecordType
    source_record_id: str
    jurisdiction: str
    store: StoreRef
    inspection_date: date
    inspection_type: InspectionType
    result: Result = Result.UNKNOWN
    date_precision: DatePrecision = DatePrecision.DAY
    inspection_stage: str | None = None
    items_checked: int | None = None
    overcharges: int | None = None
    undercharges: int | None = None
    devices_tested: int | None = None
    devices_rejected: int | None = None
    seal_status: str | None = None
    penalty_amount: Decimal | None = None
    notes: str | None = None
    source_url: str | None = None
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def overcharge_rate(self) -> float | None:
        if self.items_checked and self.overcharges is not None:
            return self.overcharges / self.items_checked
        return None

    @property
    def error_rate(self) -> float | None:
        if self.items_checked and (self.overcharges is not None or self.undercharges is not None):
            return ((self.overcharges or 0) + (self.undercharges or 0)) / self.items_checked
        return None

    def validate(self) -> list[str]:
        """Return a list of human-readable problems; empty means valid."""
        problems: list[str] = []
        if not self.source_record_id.strip():
            problems.append("source_record_id is empty")
        if not self.store.name.strip():
            problems.append("store name is empty")
        if len(self.store.state) != 2 or not self.store.state.isalpha() or not self.store.state.isupper():
            problems.append(f"state must be a two-letter code, got {self.store.state!r}")
        if not self.jurisdiction.strip():
            problems.append("jurisdiction is empty")
        for name in ("items_checked", "overcharges", "undercharges", "devices_tested", "devices_rejected"):
            value = getattr(self, name)
            if value is not None and value < 0:
                problems.append(f"{name} cannot be negative")
        if self.items_checked is not None:
            counted = (self.overcharges or 0) + (self.undercharges or 0)
            if counted > self.items_checked:
                problems.append("overcharges + undercharges exceed items_checked")
        if (
            self.devices_tested is not None
            and self.devices_rejected is not None
            and self.devices_rejected > self.devices_tested
        ):
            problems.append("devices_rejected exceeds devices_tested")
        if self.record_type is RecordType.PENALTY:
            if self.penalty_amount is None:
                problems.append("penalty records need penalty_amount")
            elif self.penalty_amount < 0:
                problems.append("penalty_amount cannot be negative")
        lat, lon = self.store.latitude, self.store.longitude
        if (lat is None) != (lon is None):
            problems.append("latitude and longitude must be given together")
        if lat is not None and not -90 <= lat <= 90:
            problems.append("latitude out of range")
        if lon is not None and not -180 <= lon <= 180:
            problems.append("longitude out of range")
        if self.date_precision is DatePrecision.MONTH and self.inspection_date.day != 1:
            problems.append("month-precision dates must fall on the first of the month")
        return problems
