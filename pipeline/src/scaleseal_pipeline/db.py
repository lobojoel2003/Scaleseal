"""Database access: migrations, directory sync and the record loader."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from importlib import resources
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from .adapters.base import SourceDocument
from .models import Record
from .normalize import display_name, store_id_for, store_match_key

_MIGRATION_LOCK = 72_727_301


class ConfigError(RuntimeError):
    pass


def database_url(explicit: str | None = None) -> str:
    url = explicit or os.environ.get("SCALESEAL_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise ConfigError("set SCALESEAL_DATABASE_URL (e.g. postgresql://scaleseal@localhost/scaleseal)")
    return url


def connect(url: str | None = None, **kwargs: Any) -> psycopg.Connection[Any]:
    return psycopg.connect(database_url(url), **kwargs)


def migrations() -> list[tuple[str, str]]:
    folder = resources.files("scaleseal_pipeline.migrations")
    files = sorted((p for p in folder.iterdir() if p.name.endswith(".sql")), key=lambda p: p.name)
    return [(p.name.removesuffix(".sql"), p.read_text(encoding="utf-8")) for p in files]


def migrate(conn: psycopg.Connection[Any]) -> list[str]:
    """Apply pending migrations in order; return the versions applied."""
    applied_now: list[str] = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_MIGRATION_LOCK,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
        for version, sql in migrations():
            if version in applied:
                continue
            conn.execute(sql.encode("utf-8"))
            conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (version,))
            applied_now.append(version)
    return applied_now


def sync_jurisdictions(conn: psycopg.Connection[Any], entries: Iterable[dict[str, Any]]) -> int:
    count = 0
    with conn.transaction():
        for entry in entries:
            columns = [k for k in entry if k != "code"]
            conn.execute(
                f"""
                INSERT INTO jurisdictions (code, {", ".join(columns)})
                VALUES (%(code)s, {", ".join(f"%({c})s" for c in columns)})
                ON CONFLICT (code) DO UPDATE SET
                    {", ".join(f"{c} = EXCLUDED.{c}" for c in columns)},
                    updated_at = now()
                """,
                entry,
            )
            count += 1
    return count


@dataclass
class LoadStats:
    source_id: int | None = None
    records: int = 0
    inserted: int = 0
    updated: int = 0
    stores_created: int = 0
    skipped: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "records": self.records,
            "inserted": self.inserted,
            "updated": self.updated,
            "stores_created": self.stores_created,
            "skipped": len(self.skipped),
        }


_STORE_UPSERT = """
INSERT INTO stores (id, match_key, name, chain, store_number, address, city, state, zip, county, geom, geocode_source)
VALUES (%(id)s, %(match_key)s, %(name)s, %(chain)s, %(store_number)s, %(address)s, %(city)s, %(state)s,
        %(zip)s, %(county)s,
        CASE WHEN %(lon)s::float8 IS NULL THEN NULL
             ELSE ST_SetSRID(ST_MakePoint(%(lon)s::float8, %(lat)s::float8), 4326) END,
        CASE WHEN %(lon)s::float8 IS NULL THEN NULL ELSE 'source' END)
ON CONFLICT (id) DO UPDATE SET
    chain = coalesce(stores.chain, EXCLUDED.chain),
    store_number = coalesce(stores.store_number, EXCLUDED.store_number),
    address = coalesce(stores.address, EXCLUDED.address),
    city = coalesce(stores.city, EXCLUDED.city),
    zip = coalesce(stores.zip, EXCLUDED.zip),
    county = coalesce(stores.county, EXCLUDED.county),
    geom = CASE WHEN EXCLUDED.geom IS NOT NULL AND coalesce(stores.geocode_source, '') <> 'manual'
                THEN EXCLUDED.geom ELSE stores.geom END,
    geocode_source = CASE WHEN EXCLUDED.geom IS NOT NULL AND coalesce(stores.geocode_source, '') <> 'manual'
                THEN 'source' ELSE stores.geocode_source END,
    updated_at = now()
RETURNING (xmax = 0) AS inserted
"""

_INSPECTION_UPSERT = """
INSERT INTO inspections (
    record_uid, store_id, source_id, source_record_id, jurisdiction_code, record_type, inspection_date,
    date_precision, inspection_type, inspection_stage, result, items_checked, overcharges, undercharges,
    devices_tested, devices_rejected, seal_status, penalty_amount, notes, source_url, raw)
VALUES (
    %(record_uid)s, %(store_id)s, %(source_id)s, %(source_record_id)s, %(jurisdiction)s, %(record_type)s,
    %(inspection_date)s, %(date_precision)s, %(inspection_type)s, %(inspection_stage)s, %(result)s,
    %(items_checked)s, %(overcharges)s, %(undercharges)s, %(devices_tested)s, %(devices_rejected)s,
    %(seal_status)s, %(penalty_amount)s, %(notes)s, %(source_url)s, %(raw)s)
ON CONFLICT (record_uid) DO UPDATE SET
    store_id = EXCLUDED.store_id,
    source_id = EXCLUDED.source_id,
    jurisdiction_code = EXCLUDED.jurisdiction_code,
    record_type = EXCLUDED.record_type,
    inspection_date = EXCLUDED.inspection_date,
    date_precision = EXCLUDED.date_precision,
    inspection_type = EXCLUDED.inspection_type,
    inspection_stage = EXCLUDED.inspection_stage,
    result = EXCLUDED.result,
    items_checked = EXCLUDED.items_checked,
    overcharges = EXCLUDED.overcharges,
    undercharges = EXCLUDED.undercharges,
    devices_tested = EXCLUDED.devices_tested,
    devices_rejected = EXCLUDED.devices_rejected,
    seal_status = EXCLUDED.seal_status,
    penalty_amount = EXCLUDED.penalty_amount,
    notes = EXCLUDED.notes,
    source_url = EXCLUDED.source_url,
    raw = EXCLUDED.raw,
    updated_at = now()
RETURNING (xmax = 0) AS inserted
"""


def load_records(
    conn: psycopg.Connection[Any],
    *,
    source_key: str,
    adapter_key: str,
    document: SourceDocument,
    records: Iterable[Record],
    title: str | None = None,
    jurisdiction: str | None = None,
    namespace: str | None = None,
    warnings: Iterable[str] = (),
    refresh: bool = True,
) -> LoadStats:
    """Load one document's records in a single transaction.

    Re-loading the same records updates them in place: a record's identity is
    ``namespace:source_record_id`` (the namespace defaults to the source key).
    """
    records = list(records)
    warnings = list(warnings)
    stats = LoadStats(records=len(records))
    namespace = namespace or source_key
    with conn.transaction():
        known = {row[0] for row in conn.execute("SELECT code FROM jurisdictions")}
        if jurisdiction is None:
            codes = {r.jurisdiction for r in records}
            jurisdiction = codes.pop() if len(codes) == 1 else None
        if jurisdiction is not None and jurisdiction not in known:
            raise ValueError(
                f"unknown jurisdiction {jurisdiction!r}; add it to jurisdictions.yaml and run `scaleseal directory sync`"
            )
        row = conn.execute(
            """
            INSERT INTO sources (source_key, adapter, kind, jurisdiction_code, title, url, content_sha256,
                                 retrieved_at, record_count, warning_count)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (source_key, content_sha256) DO UPDATE SET
                retrieved_at = EXCLUDED.retrieved_at, record_count = EXCLUDED.record_count,
                warning_count = EXCLUDED.warning_count, title = EXCLUDED.title, loaded_at = now()
            RETURNING id
            """,
            (
                source_key,
                adapter_key,
                document.kind,
                jurisdiction,
                title or document.title,
                document.url,
                document.sha256,
                document.retrieved_at,
                len(records),
                len(warnings),
            ),
        ).fetchone()
        assert row is not None
        stats.source_id = int(row[0])
        stores_done: set[str] = set()
        for record in records:
            if record.jurisdiction not in known:
                stats.skipped.append(f"{record.source_record_id}: unknown jurisdiction {record.jurisdiction}")
                continue
            store = record.store
            match_key = store_match_key(store)
            store_id = store_id_for(match_key)
            if store_id not in stores_done:
                created = conn.execute(
                    _STORE_UPSERT,
                    {
                        "id": store_id,
                        "match_key": match_key,
                        "name": display_name(store.name),
                        "chain": store.chain,
                        "store_number": store.store_number,
                        "address": store.address,
                        "city": store.city,
                        "state": store.state,
                        "zip": store.zip,
                        "county": store.county,
                        "lat": store.latitude,
                        "lon": store.longitude,
                    },
                ).fetchone()
                if created and created[0]:
                    stats.stores_created += 1
                stores_done.add(store_id)
            inserted = conn.execute(
                _INSPECTION_UPSERT,
                {
                    "record_uid": f"{namespace}:{record.source_record_id}",
                    "store_id": store_id,
                    "source_id": stats.source_id,
                    "source_record_id": record.source_record_id,
                    "jurisdiction": record.jurisdiction,
                    "record_type": record.record_type.value,
                    "inspection_date": record.inspection_date,
                    "date_precision": record.date_precision.value,
                    "inspection_type": record.inspection_type.value,
                    "inspection_stage": record.inspection_stage,
                    "result": record.result.value,
                    "items_checked": record.items_checked,
                    "overcharges": record.overcharges,
                    "undercharges": record.undercharges,
                    "devices_tested": record.devices_tested,
                    "devices_rejected": record.devices_rejected,
                    "seal_status": record.seal_status,
                    "penalty_amount": record.penalty_amount,
                    "notes": record.notes,
                    "source_url": record.source_url,
                    "raw": Jsonb(json.loads(json.dumps(record.raw, default=str))),
                },
            ).fetchone()
            if inserted and inserted[0]:
                stats.inserted += 1
            else:
                stats.updated += 1
        if refresh:
            refresh_status(conn)
    return stats


def refresh_status(conn: psycopg.Connection[Any]) -> None:
    conn.execute("REFRESH MATERIALIZED VIEW store_status")


def remove_source(conn: psycopg.Connection[Any], source_id: int) -> int:
    """Delete one loaded source and the records whose latest version came from it."""
    with conn.transaction():
        cur = conn.execute("DELETE FROM inspections WHERE source_id = %s", (source_id,))
        deleted = cur.rowcount
        conn.execute("DELETE FROM sources WHERE id = %s", (source_id,))
        conn.execute("DELETE FROM stores s WHERE NOT EXISTS (SELECT 1 FROM inspections i WHERE i.store_id = s.id)")
        refresh_status(conn)
    return deleted
