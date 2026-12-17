"""Spreadsheet and CSV adapters with column mapping.

Records-request responses and open-data portals both arrive as tables whose
headers differ from agency to agency. :class:`TabularMapping` maps them onto
canonical fields, first from an explicit mapping (YAML) and then by matching
headers against a list of common synonyms, so most files convert with no
configuration at all.
"""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..models import InspectionType, Record, RecordType, Result, StoreRef
from ..normalize import clean_space, normalize_state, normalize_zip, split_store_name
from ..parsing import (
    is_blank,
    parse_date,
    parse_decimal,
    parse_float,
    parse_inspection_type,
    parse_int,
    parse_result,
)
from .base import Adapter, ParseReport, SourceDocument, register

#: Header synonyms, most specific first. Headers are compared after
#: lower-casing and collapsing punctuation to single spaces.
SYNONYMS: dict[str, list[str]] = {
    "source_record_id": ["source record id", "inspection id", "inspection number", "inspection no", "record id", "report number", "report no", "id", "_id", "objectid"],
    "store_name": ["store name", "business name", "establishment name", "establishment", "facility name", "facility", "dba", "doing business as", "business", "location name", "store", "name", "company", "firm name", "retailer"],
    "store_number": ["store number", "store no", "store", "unit number"],
    "chain": ["chain", "brand", "owner", "parent company", "corporation"],
    "address": ["address", "street address", "address 1", "address1", "street", "location address", "site address", "physical address", "business address", "location"],
    "city": ["city", "municipality", "town", "locality", "site city", "business city"],
    "state": ["state", "st", "site state"],
    "zip": ["zip", "zip code", "zipcode", "postal code", "zip5", "site zip"],
    "county": ["county", "county name"],
    "latitude": ["latitude", "lat", "y"],
    "longitude": ["longitude", "lon", "lng", "long", "x"],
    "inspection_date": ["inspection date", "date of inspection", "insp date", "date inspected", "inspected date", "test date", "visit date", "activity date", "date"],
    "inspection_type": ["inspection type", "device type", "device category", "test type", "program", "inspection category", "category", "type", "device"],
    "inspection_stage": ["inspection stage", "visit type", "initial or follow up", "reinspection"],
    "result": ["result", "inspection result", "results", "pass fail", "status", "outcome", "compliance", "compliance status", "disposition", "overall result"],
    "items_checked": ["items checked", "items tested", "items scanned", "items inspected", "number of items", "sample size", "lot size", "items", "total items"],
    "overcharges": ["overcharges", "overcharge", "over charges", "items overcharged", "number overcharged", "over"],
    "undercharges": ["undercharges", "undercharge", "under charges", "items undercharged", "number undercharged", "under"],
    "devices_tested": ["devices tested", "devices inspected", "number of devices", "total devices", "quantity tested", "devices", "meters tested", "units tested", "number tested"],
    "devices_rejected": ["devices rejected", "devices failed", "rejected devices", "failed devices", "number rejected", "rejected", "units rejected", "number failed"],
    "seal_status": ["seal status", "seal", "sealed", "tag"],
    "penalty_amount": ["penalty amount", "fine amount", "civil penalty", "penalty", "fine", "amount paid", "fine paid", "assessed penalty"],
    "notes": ["notes", "comments", "remarks", "violations", "violation", "findings", "description"],
    "source_url": ["source url", "url", "link", "record url"],
}  # fmt: skip


def normalize_header(header: object) -> str:
    text = str(header or "").strip().lower().replace("#", " number ")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class TabularMapping:
    """How a table maps onto canonical records. Loadable from YAML."""

    jurisdiction: str
    state: str | None = None
    county: str | None = None
    columns: dict[str, str | list[str]] = field(default_factory=dict)
    values: dict[str, dict[str, str]] = field(default_factory=dict)
    defaults: dict[str, Any] = field(default_factory=dict)
    id_columns: list[str] = field(default_factory=list)
    source_url: str | None = None
    sheet: str | None = None
    auto: bool = True
    price_fail_threshold: float | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TabularMapping:
        allowed = set(cls.__dataclass_fields__)
        unknown = set(data) - allowed
        if unknown:
            raise ValueError("unknown mapping keys: " + ", ".join(sorted(unknown)))
        if "jurisdiction" not in data:
            raise ValueError("a mapping needs a jurisdiction")
        return cls(**data)

    @classmethod
    def from_yaml(cls, path: str | Path) -> TabularMapping:
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(yaml.safe_load(fh) or {})

    def resolve(self, headers: list[str]) -> dict[str, str]:
        """Return ``{canonical_field: original_header}`` for this table."""
        by_norm = {normalize_header(h): h for h in headers if not is_blank(h)}
        mapping: dict[str, str] = {}
        used: set[str] = set()
        for fname, wanted in self.columns.items():
            if fname not in SYNONYMS:
                raise ValueError(f"unknown canonical field {fname!r} in mapping")
            for candidate in [wanted] if isinstance(wanted, str) else wanted:
                norm = normalize_header(candidate)
                if norm in by_norm:
                    mapping[fname] = by_norm[norm]
                    used.add(norm)
                    break
            else:
                raise ValueError(f"mapping says {fname} is in column {wanted!r}, but the file has no such column")
        if self.auto:
            for fname, synonyms in SYNONYMS.items():
                if fname in mapping:
                    continue
                for synonym in synonyms:
                    if synonym in by_norm and synonym not in used:
                        mapping[fname] = by_norm[synonym]
                        used.add(synonym)
                        break
        return mapping


def _read_table(document: SourceDocument, sheet: str | None) -> tuple[list[str], list[dict[str, Any]]]:
    content = document.content
    is_xlsx = content[:2] == b"PK" or (document.content_type or "").endswith("spreadsheetml.sheet")
    if is_xlsx:
        from openpyxl import load_workbook

        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        worksheet = workbook[sheet] if sheet else workbook.worksheets[0]
        rows = [list(r) for r in worksheet.iter_rows(values_only=True)]
        workbook.close()
        header_index = _find_header_row(rows)
        headers = [str(h).strip() if h is not None else f"column_{i}" for i, h in enumerate(rows[header_index])]
        data = [
            dict(zip(headers, r, strict=False)) for r in rows[header_index + 1 :] if any(not is_blank(c) for c in r)
        ]
        return headers, data
    text = document.text()
    sample = text[:4096]
    try:
        dialect: type[csv.Dialect] | csv.Dialect = csv.Sniffer().sniff(sample, delimiters=",\t;|")
    except csv.Error:
        dialect = csv.excel
    rows_raw = list(csv.reader(io.StringIO(text), dialect))
    header_index = _find_header_row(rows_raw)
    headers = [h.strip() for h in rows_raw[header_index]]
    data = [
        dict(zip(headers, r, strict=False)) for r in rows_raw[header_index + 1 :] if any(not is_blank(c) for c in r)
    ]
    return headers, data


def _find_header_row(rows: list[list[Any]]) -> int:
    """Agencies often put a title and blank lines above the header row."""
    known = {s for synonyms in SYNONYMS.values() for s in synonyms}
    best, best_score = 0, -1
    for index, row in enumerate(rows[:25]):
        score = sum(1 for cell in row if normalize_header(cell) in known)
        if score > best_score:
            best, best_score = index, score
    return best


def _row_id(row: dict[str, Any], columns: Iterable[str]) -> str:
    parts = [str(row.get(c) if row.get(c) is not None else "") for c in columns]
    digest = hashlib.sha1("\x1f".join(parts).encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
    return f"row-{digest}"


@register
class TabularAdapter(Adapter):
    """Convert any CSV or XLSX table using a :class:`TabularMapping`."""

    key = "tabular"
    title = "Spreadsheet or CSV with column mapping"
    jurisdiction = "*"
    kind = "records_request"

    def __init__(self, mapping: TabularMapping | dict[str, Any] | None = None, **options: Any) -> None:
        super().__init__(**options)
        if mapping is None:
            raise ValueError("TabularAdapter needs a mapping")
        self.mapping = mapping if isinstance(mapping, TabularMapping) else TabularMapping.from_dict(mapping)

    def parse(self, document: SourceDocument) -> ParseReport:
        headers, rows = _read_table(document, self.mapping.sheet)
        resolved = self.mapping.resolve(headers)
        report = ParseReport()
        if "store_name" not in resolved:
            report.warnings.append("no store name column found; headers were: " + ", ".join(headers))
            return report
        if "inspection_date" not in resolved:
            report.warnings.append("no inspection date column found; headers were: " + ", ".join(headers))
            return report
        seen: dict[str, int] = {}
        for index, row in enumerate(rows, start=1):
            try:
                records = list(self._row_records(row, resolved, headers, document))
            except ValueError as exc:
                report.warnings.append(f"row {index}: {exc}")
                continue
            for record in records:
                base = record.source_record_id
                if base in seen:
                    seen[base] += 1
                    record.source_record_id = f"{base}-{seen[base]}"
                else:
                    seen[base] = 1
                problems = record.validate()
                if problems:
                    report.warnings.append(f"row {index}: " + "; ".join(problems))
                else:
                    report.records.append(record)
        return report

    def _value(self, row: dict[str, Any], resolved: dict[str, str], fname: str) -> Any:
        header = resolved.get(fname)
        value = row.get(header) if header else None
        if is_blank(value):
            value = self.mapping.defaults.get(fname)
        if isinstance(value, str):
            value = clean_space(value)
        table = self.mapping.values.get(fname)
        if table and value is not None:
            lowered = str(value).strip().lower()
            for raw, canonical in table.items():
                if str(raw).strip().lower() == lowered:
                    return canonical
        return value

    def _row_records(
        self, row: dict[str, Any], resolved: dict[str, str], headers: list[str], document: SourceDocument
    ) -> Iterator[Record]:
        def v(fname: str) -> Any:
            return self._value(row, resolved, fname)

        name = clean_space(str(v("store_name") or ""))
        if not name:
            raise ValueError("blank store name")
        when = parse_date(v("inspection_date"))
        if when is None:
            raise ValueError(f"unreadable inspection date {v('inspection_date')!r}")
        state = normalize_state(str(v("state") or "")) or normalize_state(self.mapping.state)
        if not state:
            raise ValueError("no state; set `state:` in the mapping")
        chain_guess, number_guess = split_store_name(name)
        store = StoreRef(
            name=name,
            state=state,
            address=clean_space(str(v("address"))) if v("address") is not None else None,
            city=clean_space(str(v("city"))) if v("city") is not None else None,
            zip=normalize_zip(v("zip")),
            county=(clean_space(str(v("county"))) if v("county") is not None else None) or self.mapping.county,
            store_number=clean_space(str(v("store_number")))
            if v("store_number") is not None and resolved.get("store_number") != resolved.get("store_name")
            else number_guess,
            chain=clean_space(str(v("chain"))) if v("chain") is not None else chain_guess,
            latitude=parse_float(v("latitude")),
            longitude=parse_float(v("longitude")),
        )
        if store.latitude == 0 and store.longitude == 0:
            store.latitude = store.longitude = None
        if store.county and store.county.lower().endswith(" county"):
            store.county = store.county[: -len(" county")]

        type_raw = v("inspection_type")
        kind = parse_inspection_type(type_raw) or InspectionType.OTHER
        result_raw = v("result")
        result = parse_result(result_raw)
        items, over, under = parse_int(v("items_checked")), parse_int(v("overcharges")), parse_int(v("undercharges"))
        tested, rejected = parse_int(v("devices_tested")), parse_int(v("devices_rejected"))
        derived: str | None = None
        if result is None and tested and rejected is not None:
            result, derived = (Result.FAIL if rejected > 0 else Result.PASS), "devices_rejected"
        threshold = self.mapping.price_fail_threshold
        if result is None and threshold is not None and items and over is not None:
            result, derived = (Result.FAIL if over / items > threshold else Result.PASS), "overcharge_threshold"
        if type_raw is None and (items is not None or over is not None):
            kind = InspectionType.PRICE_VERIFICATION
        penalty = parse_decimal(v("penalty_amount"))

        record_id = clean_space(str(v("source_record_id"))) if v("source_record_id") is not None else None
        if not record_id:
            record_id = _row_id(row, self.mapping.id_columns or headers)
        url = clean_space(str(v("source_url"))) if v("source_url") is not None else None
        if not url and self.mapping.source_url:
            url = self.mapping.source_url.format(
                id=record_id, **{normalize_header(k).replace(" ", "_"): val for k, val in row.items()}
            )
        url = url or document.url
        raw = {str(k): (str(val) if val is not None else None) for k, val in row.items()}
        if derived:
            raw["_result_derived_from"] = derived
        notes = clean_space(str(v("notes"))) if v("notes") is not None else None

        has_inspection = any(
            x is not None for x in (result, items, over, under, tested, rejected, v("inspection_type"))
        )
        if has_inspection or penalty is None:
            yield Record(
                record_type=RecordType.INSPECTION,
                source_record_id=record_id,
                jurisdiction=self.mapping.jurisdiction,
                store=store,
                inspection_date=when,
                inspection_type=kind,
                inspection_stage=clean_space(str(v("inspection_stage"))) if v("inspection_stage") is not None else None,
                result=result or Result.UNKNOWN,
                items_checked=items,
                overcharges=over,
                undercharges=under,
                devices_tested=tested,
                devices_rejected=rejected,
                seal_status=clean_space(str(v("seal_status"))) if v("seal_status") is not None else None,
                notes=notes,
                source_url=url,
                raw=raw,
            )
        if penalty is not None and penalty > 0:
            yield Record(
                record_type=RecordType.PENALTY,
                source_record_id=f"{record_id}-penalty",
                jurisdiction=self.mapping.jurisdiction,
                store=store,
                inspection_date=when,
                inspection_type=kind,
                penalty_amount=penalty,
                notes=notes,
                source_url=url,
                raw=raw,
            )


@register
class CkanAdapter(TabularAdapter):
    """Tables published on a CKAN open-data portal (WPRDC, data.gov, ...)."""

    key = "ckan"
    title = "CKAN open-data portal dataset"
    kind = "published"

    def __init__(
        self,
        mapping: TabularMapping | dict[str, Any] | None = None,
        base_url: str = "",
        query: str = "",
        title_pattern: str = ".*",
        package_id: str | None = None,
        **options: Any,
    ) -> None:
        super().__init__(mapping=mapping, **options)
        self.base_url = base_url.rstrip("/")
        self.query = query
        self.title_pattern = re.compile(title_pattern, re.I)
        self.package_id = package_id

    def discover(self, client: Any) -> list[str]:
        api = f"{self.base_url}/api/3/action"
        if self.package_id:
            response = client.get(f"{api}/package_show", params={"id": self.package_id})
            response.raise_for_status()
            packages = [response.json()["result"]]
        else:
            response = client.get(f"{api}/package_search", params={"q": self.query, "rows": 50})
            response.raise_for_status()
            packages = [
                p for p in response.json()["result"]["results"] if self.title_pattern.search(p.get("title", ""))
            ]
        urls: list[str] = []
        for package in packages:
            for resource in package.get("resources", []):
                fmt = (resource.get("format") or "").lower()
                if fmt in {"csv", "xlsx", "xls"} and resource.get("url"):
                    urls.append(resource["url"])
        return urls


@register
class SocrataAdapter(TabularAdapter):
    """Tables published on a Socrata open-data portal (``/resource/<id>.csv``)."""

    key = "socrata"
    title = "Socrata open-data portal dataset"
    kind = "published"

    def __init__(
        self,
        mapping: TabularMapping | dict[str, Any] | None = None,
        domain: str = "",
        dataset: str = "",
        limit: int = 500_000,
        **options: Any,
    ) -> None:
        super().__init__(mapping=mapping, **options)
        self.domain = domain
        self.dataset = dataset
        self.limit = limit

    def discover(self, client: Any) -> list[str]:
        return [f"https://{self.domain}/resource/{self.dataset}.csv?$limit={self.limit}"]


@register
class CsvUrlAdapter(TabularAdapter):
    """A table at a fixed URL."""

    key = "csv-url"
    title = "Table at a fixed URL"
    kind = "published"

    def __init__(self, mapping: TabularMapping | dict[str, Any] | None = None, url: str = "", **options: Any) -> None:
        super().__init__(mapping=mapping, **options)
        self.url = url

    def discover(self, client: Any) -> list[str]:
        return [self.url]
