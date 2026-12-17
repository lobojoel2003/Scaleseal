"""The Scaleseal canonical CSV format.

Every adapter can write this format, and records-request data that has been
put in this format loads with ``scaleseal import``. The column list below is
the contract; see ``docs/canonical-format.md`` for the full specification.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from typing import IO, Any, TextIO

from .models import DatePrecision, InspectionType, Record, RecordType, Result, StoreRef
from .normalize import clean_space, normalize_state, normalize_zip
from .parsing import parse_date, parse_decimal, parse_float, parse_int

COLUMNS: list[str] = [
    "record_type",
    "source_record_id",
    "jurisdiction",
    "store_name",
    "store_number",
    "chain",
    "address",
    "city",
    "state",
    "zip",
    "county",
    "latitude",
    "longitude",
    "inspection_date",
    "date_precision",
    "inspection_type",
    "inspection_stage",
    "result",
    "items_checked",
    "overcharges",
    "undercharges",
    "devices_tested",
    "devices_rejected",
    "seal_status",
    "penalty_amount",
    "notes",
    "source_url",
]

REQUIRED: frozenset[str] = frozenset(
    {"record_type", "source_record_id", "jurisdiction", "store_name", "state", "inspection_date", "inspection_type"}
)

COLUMN_HELP: dict[str, str] = {
    "record_type": "inspection or penalty",
    "source_record_id": "ID that is unique within this source (inspection number, row number, permit + date)",
    "jurisdiction": "Scaleseal jurisdiction code of the agency, e.g. NC or PA-ALLEGHENY",
    "store_name": "Store name as the agency wrote it",
    "store_number": "Chain store number, if any",
    "chain": "Chain or brand, if any",
    "address": "Street address",
    "city": "City or town",
    "state": "Two-letter state code",
    "zip": "ZIP code",
    "county": "County name without the word County",
    "latitude": "WGS84 latitude, if the agency gives one",
    "longitude": "WGS84 longitude, if the agency gives one",
    "inspection_date": "YYYY-MM-DD (for penalties: the date the fine was paid or announced)",
    "date_precision": "day (default) or month when the source gives only the month",
    "inspection_type": "price_verification, fuel_dispenser, scale, package or other",
    "inspection_stage": "initial, follow_up or reinspection, if known",
    "result": "pass, fail or unknown",
    "items_checked": "Price checks: number of items scanned",
    "overcharges": "Price checks: items that rang up higher than the posted price",
    "undercharges": "Price checks: items that rang up lower than the posted price",
    "devices_tested": "Pump or scale tests: devices tested",
    "devices_rejected": "Pump or scale tests: devices rejected or taken out of service",
    "seal_status": "Scale or pump seal outcome, e.g. sealed, rejected, red-tagged",
    "penalty_amount": "Penalties: amount in US dollars",
    "notes": "Free text from the record",
    "source_url": "Link to the record or the document it came from",
}


class CanonicalFormatError(ValueError):
    """Raised when a file is not in the canonical format at all."""


@dataclass
class RowError:
    row: int
    problems: list[str]

    def __str__(self) -> str:
        return f"row {self.row}: " + "; ".join(self.problems)


@dataclass
class ReadResult:
    records: list[Record] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)


def record_to_row(record: Record) -> dict[str, str]:
    store = record.store

    def fmt(value: object) -> str:
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.6f}".rstrip("0").rstrip(".")
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        return str(value)

    return {
        "record_type": record.record_type.value,
        "source_record_id": record.source_record_id,
        "jurisdiction": record.jurisdiction,
        "store_name": store.name,
        "store_number": fmt(store.store_number),
        "chain": fmt(store.chain),
        "address": fmt(store.address),
        "city": fmt(store.city),
        "state": store.state,
        "zip": fmt(store.zip),
        "county": fmt(store.county),
        "latitude": fmt(store.latitude),
        "longitude": fmt(store.longitude),
        "inspection_date": record.inspection_date.isoformat(),
        "date_precision": record.date_precision.value,
        "inspection_type": record.inspection_type.value,
        "inspection_stage": fmt(record.inspection_stage),
        "result": record.result.value,
        "items_checked": fmt(record.items_checked),
        "overcharges": fmt(record.overcharges),
        "undercharges": fmt(record.undercharges),
        "devices_tested": fmt(record.devices_tested),
        "devices_rejected": fmt(record.devices_rejected),
        "seal_status": fmt(record.seal_status),
        "penalty_amount": fmt(record.penalty_amount),
        "notes": fmt(record.notes),
        "source_url": fmt(record.source_url),
    }


def write_csv(records: Iterable[Record], out: TextIO) -> int:
    writer = csv.DictWriter(out, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    count = 0
    for record in records:
        writer.writerow(record_to_row(record))
        count += 1
    return count


def template_csv() -> str:
    """An empty canonical CSV with a header row, for agencies and volunteers."""
    buffer = io.StringIO()
    csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n").writeheader()
    return buffer.getvalue()


def row_to_record(row: dict[str, str | None]) -> tuple[Record | None, list[str]]:
    """Convert one canonical CSV row into a record, or explain why not."""
    problems: list[str] = []
    get = {k: clean_space(v) if isinstance(v, str) else v for k, v in row.items()}

    def enum_value(enum_cls: Any, name: str, default: Any = None) -> Any:
        raw = get.get(name)
        if not raw:
            return default
        try:
            return enum_cls(str(raw).lower())
        except ValueError:
            allowed = ", ".join(e.value for e in enum_cls)
            problems.append(f"{name} must be one of {allowed}; got {raw!r}")
            return default

    for column in sorted(REQUIRED):
        if not get.get(column):
            problems.append(f"{column} is required")
    if problems:
        return None, problems

    record_type = enum_value(RecordType, "record_type")
    inspection_type = enum_value(InspectionType, "inspection_type")
    result = enum_value(Result, "result", Result.UNKNOWN)
    precision = enum_value(DatePrecision, "date_precision", DatePrecision.DAY)
    state = normalize_state(get.get("state"))
    if not state:
        problems.append(f"state is not a US state: {get.get('state')!r}")
    when = parse_date(get.get("inspection_date"))
    if when is None:
        problems.append(f"inspection_date is not a date: {get.get('inspection_date')!r}")

    def number(name: str) -> int | None:
        raw = get.get(name)
        value = parse_int(raw)
        if raw and value is None:
            problems.append(f"{name} is not a whole number: {raw!r}")
        return value

    def coordinate(name: str) -> float | None:
        raw = get.get(name)
        value = parse_float(raw)
        if raw and value is None:
            problems.append(f"{name} is not a number: {raw!r}")
        return value

    items, over, under = number("items_checked"), number("overcharges"), number("undercharges")
    tested, rejected = number("devices_tested"), number("devices_rejected")
    lat, lon = coordinate("latitude"), coordinate("longitude")
    penalty_raw = get.get("penalty_amount")
    penalty = parse_decimal(penalty_raw)
    if penalty_raw and penalty is None:
        problems.append(f"penalty_amount is not an amount: {penalty_raw!r}")
    if problems or record_type is None or inspection_type is None or when is None or state is None:
        return None, problems

    if precision is DatePrecision.MONTH:
        when = when.replace(day=1)
    record = Record(
        record_type=record_type,
        source_record_id=str(get["source_record_id"]),
        jurisdiction=str(get["jurisdiction"]).upper(),
        store=StoreRef(
            name=str(get["store_name"]),
            state=state,
            address=get.get("address"),
            city=get.get("city"),
            zip=normalize_zip(get.get("zip")),
            county=get.get("county"),
            store_number=get.get("store_number"),
            chain=get.get("chain"),
            latitude=lat,
            longitude=lon,
        ),
        inspection_date=when,
        date_precision=precision,
        inspection_type=inspection_type,
        inspection_stage=get.get("inspection_stage"),
        result=result,
        items_checked=items,
        overcharges=over,
        undercharges=under,
        devices_tested=tested,
        devices_rejected=rejected,
        seal_status=get.get("seal_status"),
        penalty_amount=penalty,
        notes=get.get("notes"),
        source_url=get.get("source_url"),
    )
    problems.extend(record.validate())
    return (None, problems) if problems else (record, [])


def read_csv(stream: IO[str]) -> ReadResult:
    """Read a canonical CSV. Unknown columns are ignored; missing ones are errors."""
    reader = csv.DictReader(stream)
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = sorted(REQUIRED - set(header))
    if missing:
        raise CanonicalFormatError("not a Scaleseal canonical CSV; missing columns: " + ", ".join(missing))
    reader.fieldnames = header
    result = ReadResult()
    seen: set[str] = set()
    for line_number, row in enumerate(reader, start=2):
        record, problems = row_to_record(row)
        if record is not None:
            key = f"{record.jurisdiction}|{record.source_record_id}"
            if key in seen:
                problems = [f"duplicate source_record_id {record.source_record_id!r}"]
                record = None
            else:
                seen.add(key)
        if record is None:
            result.errors.append(RowError(line_number, problems))
        else:
            result.records.append(record)
    return result


def iter_rows(records: Iterable[Record]) -> Iterator[dict[str, str]]:
    for record in records:
        yield record_to_row(record)
