"""``scaleseal`` command-line interface."""

from __future__ import annotations

import argparse
import io
import json
import sys
from collections.abc import Sequence
from importlib import resources
from pathlib import Path
from typing import Any

from . import __version__
from .adapters import SourceDocument, registry
from .adapters.base import ParseReport
from .adapters.tabular import TabularAdapter, TabularMapping
from .canonical import CanonicalFormatError, read_csv, template_csv, write_csv
from .directory import catalog_source, load_catalog, load_jurisdictions


def _print(obj: Any) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _connect(args: argparse.Namespace) -> Any:
    from .db import connect

    return connect(args.database_url)


def cmd_version(args: argparse.Namespace) -> int:
    print(f"scaleseal-pipeline {__version__}")
    return 0


def cmd_migrate(args: argparse.Namespace) -> int:
    from .db import migrate, sync_jurisdictions

    with _connect(args) as conn:
        applied = migrate(conn)
        synced = sync_jurisdictions(conn, load_jurisdictions(args.directory)) if args.sync_directory else 0
    print(f"applied migrations: {', '.join(applied) or 'none (up to date)'}")
    if args.sync_directory:
        print(f"jurisdictions synced: {synced}")
    return 0


def cmd_directory_sync(args: argparse.Namespace) -> int:
    from .db import sync_jurisdictions

    entries = load_jurisdictions(args.file)
    with _connect(args) as conn:
        count = sync_jurisdictions(conn, entries)
    print(f"jurisdictions synced: {count}")
    return 0


def cmd_sources(args: argparse.Namespace) -> int:
    adapters = [
        {"key": k, "title": cls.title, "jurisdiction": cls.jurisdiction} for k, cls in sorted(registry().items())
    ]
    catalog = [
        {"key": s.key, "adapter": s.adapter, "jurisdiction": s.jurisdiction, "status": s.status, "title": s.title}
        for s in load_catalog(args.catalog)
    ]
    if args.json:
        _print({"adapters": adapters, "catalog": catalog})
        return 0
    print("Catalog sources (scaleseal fetch <key>):")
    for c in catalog:
        print(f"  {c['key']:<28} {c['jurisdiction']:<14} {c['status']:<11} {c['title']}")
    print("\nAdapters:")
    for a in adapters:
        print(f"  {a['key']:<28} {a['title']}")
    return 0


def _report_warnings(report: ParseReport, limit: int = 20) -> None:
    for warning in report.warnings[:limit]:
        print(f"  warning: {warning}", file=sys.stderr)
    if len(report.warnings) > limit:
        print(f"  ... and {len(report.warnings) - limit} more warnings", file=sys.stderr)


def cmd_fetch(args: argparse.Namespace) -> int:
    from .http import make_client

    source = catalog_source(args.source, args.catalog)
    adapter = source.build()
    all_records = []
    with make_client() as client:
        urls = args.url or adapter.discover(client)
        if args.limit:
            urls = urls[: args.limit]
        if not urls:
            print("no documents found", file=sys.stderr)
            return 1
        conn = None if (args.dry_run or args.out) else _connect(args)
        try:
            for url in urls:
                document = adapter.fetch(client, url)
                report = adapter.parse(document)
                print(f"{url}: {len(report.records)} records, {len(report.warnings)} warnings")
                _report_warnings(report)
                all_records.extend(report.records)
                if conn is not None and report.records:
                    from .db import load_records

                    stats = load_records(
                        conn,
                        source_key=source.key,
                        adapter_key=source.adapter,
                        document=document,
                        records=report.records,
                        jurisdiction=source.jurisdiction,
                        warnings=report.warnings,
                    )
                    print(f"  loaded: {stats.as_dict()}")
        finally:
            if conn is not None:
                conn.close()
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="") as fh:
            write_csv(all_records, fh)
        print(f"wrote {len(all_records)} records to {args.out}")
    return 0


def cmd_check_sources(args: argparse.Namespace) -> int:
    """Fetch and parse every catalog source without loading. Used by CI."""
    from .http import make_client

    failures = 0
    results = []
    with make_client() as client:
        for source in load_catalog(args.catalog):
            if args.only and source.key not in args.only:
                continue
            entry: dict[str, Any] = {"key": source.key, "status": source.status}
            try:
                adapter = source.build()
                urls = adapter.discover(client)
                entry["documents"] = len(urls)
                if not urls:
                    raise RuntimeError("discovery found no documents")
                document = adapter.fetch(client, urls[0])
                report = adapter.parse(document)
                entry.update(
                    url=urls[0],
                    records=len(report.records),
                    warnings=report.warnings[:5],
                    sample=[r.store.name + " " + r.inspection_date.isoformat() for r in report.records[:3]],
                    ok=bool(report.records),
                )
                if not report.records:
                    snippet = document.text()[:600].replace("\n", " ")
                    entry["snippet"] = snippet
            except Exception as exc:
                entry.update(ok=False, error=f"{type(exc).__name__}: {exc}")
            results.append(entry)
            if not entry["ok"]:
                failures += 1
            if args.github:
                level = "notice" if entry["ok"] else ("error" if source.status == "verified" else "warning")
                message = json.dumps({k: v for k, v in entry.items() if k != "key"}, default=str)
                message = message.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
                print(f"::{level} title=source {source.key}::{message}")
    if not args.github:
        _print(results)
    strict_failures = [r for r in results if not r["ok"] and r["status"] == "verified"]
    return 1 if (strict_failures or (args.strict and failures)) else 0


def cmd_convert(args: argparse.Namespace) -> int:
    mapping = TabularMapping.from_yaml(args.mapping)
    document = SourceDocument(url=args.source_url, title=Path(args.file).name, content=Path(args.file).read_bytes())
    report = TabularAdapter(mapping=mapping).parse(document)
    _report_warnings(report, limit=50)
    out = open(args.out, "w", encoding="utf-8", newline="") if args.out else sys.stdout  # noqa: SIM115
    try:
        count = write_csv(report.records, out)
    finally:
        if args.out:
            out.close()
    print(f"converted {count} records ({len(report.warnings)} rows skipped)", file=sys.stderr)
    return 0 if count else 1


def _read_canonical(path: str) -> Any:
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return read_csv(fh)


def cmd_validate(args: argparse.Namespace) -> int:
    try:
        result = _read_canonical(args.file)
    except CanonicalFormatError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for error in result.errors[:100]:
        print(f"  {error}", file=sys.stderr)
    print(f"{len(result.records)} valid records, {len(result.errors)} rows with problems")
    return 1 if result.errors else 0


def cmd_import(args: argparse.Namespace) -> int:
    from .db import load_records

    path = Path(args.file)
    try:
        result = _read_canonical(str(path))
    except CanonicalFormatError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for error in result.errors[:50]:
        print(f"  skipped {error}", file=sys.stderr)
    if result.errors and not args.allow_errors:
        print(f"{len(result.errors)} rows have problems; fix them or pass --allow-errors", file=sys.stderr)
        return 1
    if args.dry_run:
        print(f"{len(result.records)} records would be loaded")
        return 0
    jurisdictions = {r.jurisdiction for r in result.records}
    jurisdiction = args.jurisdiction or (jurisdictions.pop() if len(jurisdictions) == 1 else None)
    document = SourceDocument(url=args.url, title=args.title or path.name, content=path.read_bytes(), kind=args.kind)
    source_key = args.source_key or f"import:{(jurisdiction or 'multi').lower()}"
    with _connect(args) as conn:
        stats = load_records(
            conn,
            source_key=source_key,
            adapter_key="canonical-csv",
            document=document,
            records=result.records,
            title=args.title,
            jurisdiction=jurisdiction,
            namespace=args.namespace or (f"import:{jurisdiction}" if jurisdiction else source_key),
            warnings=[str(e) for e in result.errors],
        )
    print(json.dumps(stats.as_dict()))
    return 0


def cmd_geocode(args: argparse.Namespace) -> int:
    from .geocode import geocode_missing
    from .http import make_client

    with _connect(args) as conn, make_client(timeout=30) as client:
        stats = geocode_missing(conn, client, limit=args.limit)
    print(json.dumps(stats.__dict__))
    return 0


EXPORTS = {
    "stores.csv": """
        SELECT s.id, s.name, s.chain, s.store_number, s.address, s.city, s.state, s.zip, s.county,
               ST_Y(s.geom) AS latitude, ST_X(s.geom) AS longitude, s.geocode_source,
               st.status, st.price_checks, st.price_fails, st.recent_price_checks, st.recent_price_fails,
               st.fines_count, st.fines_total, st.last_inspection_date
        FROM stores s LEFT JOIN store_status st ON st.store_id = s.id ORDER BY s.state, s.city, s.name""",
    "inspections.csv": """
        SELECT i.id, i.store_id, s.name AS store_name, s.address, s.city, s.state, s.zip,
               i.jurisdiction_code, i.record_type, i.inspection_date, i.date_precision, i.inspection_type,
               i.inspection_stage, i.result, i.items_checked, i.overcharges, i.undercharges,
               round(i.overcharges::numeric / nullif(i.items_checked, 0), 4) AS overcharge_rate,
               i.devices_tested, i.devices_rejected, i.seal_status, i.penalty_amount, i.notes, i.source_url,
               i.source_record_id, src.title AS source_title, src.kind AS source_kind
        FROM inspections i JOIN stores s ON s.id = i.store_id JOIN sources src ON src.id = i.source_id
        ORDER BY i.inspection_date, i.id""",
    "jurisdictions.csv": "SELECT * FROM jurisdictions ORDER BY code",
    "sources.csv": """SELECT id, source_key, adapter, kind, jurisdiction_code, title, url, content_sha256,
                       retrieved_at, record_count, warning_count FROM sources ORDER BY id""",
}


def cmd_export(args: argparse.Namespace) -> int:
    out_dir = Path(args.directory)
    out_dir.mkdir(parents=True, exist_ok=True)
    with _connect(args) as conn, conn.cursor() as cur:
        for name, query in EXPORTS.items():
            with (
                (out_dir / name).open("wb") as fh,
                cur.copy(f"COPY ({query}) TO STDOUT WITH (FORMAT csv, HEADER)") as copy,
            ):
                for chunk in copy:
                    fh.write(chunk)
            print(f"wrote {out_dir / name}")
    return 0


def demo_csv_text() -> str:
    return resources.files("scaleseal_pipeline.data").joinpath("demo-inspections.csv").read_text(encoding="utf-8")


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import DEMO_URL, generate

    if args.write:
        with open(args.write, "w", encoding="utf-8", newline="") as fh:
            count = write_csv(generate(), fh)
        print(f"wrote {count} fictional demo records to {args.write}")
        return 0
    from .db import load_records, migrate, sync_jurisdictions

    text = demo_csv_text()
    result = read_csv(io.StringIO(text))
    document = SourceDocument(
        url=DEMO_URL, title="Scaleseal demo dataset (fictional)", content=text.encode(), kind="demo"
    )
    with _connect(args) as conn:
        migrate(conn)
        sync_jurisdictions(conn, load_jurisdictions())
        stats = load_records(
            conn,
            source_key="demo",
            adapter_key="canonical-csv",
            document=document,
            records=result.records,
            title=document.title,
            jurisdiction=None,
        )
    print(json.dumps(stats.as_dict()))
    return 0


def cmd_remove_source(args: argparse.Namespace) -> int:
    from .db import remove_source

    with _connect(args) as conn:
        deleted = remove_source(conn, args.source_id)
    print(f"removed source {args.source_id} and {deleted} records")
    return 0


def cmd_template(args: argparse.Namespace) -> int:
    text = template_csv()
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scaleseal",
        description="Collect public weights-and-measures inspection records and load them into PostGIS.",
    )
    parser.add_argument("--database-url", help="PostgreSQL URL (default: $SCALESEAL_DATABASE_URL)")
    parser.add_argument("--version", action="version", version=f"scaleseal-pipeline {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    p = sub.add_parser("version", help="print the version")
    p.set_defaults(func=cmd_version)

    p = sub.add_parser("migrate", help="create or upgrade the database schema")
    p.add_argument("--no-directory", dest="sync_directory", action="store_false", help="skip syncing the directory")
    p.add_argument("--directory", help="jurisdictions YAML to sync (default: bundled)")
    p.set_defaults(func=cmd_migrate)

    p = sub.add_parser("directory", help="load the jurisdiction directory into the database")
    p.add_argument("action", choices=["sync"])
    p.add_argument("--file", help="jurisdictions YAML (default: bundled)")
    p.set_defaults(func=cmd_directory_sync)

    p = sub.add_parser("sources", help="list adapters and catalog sources")
    p.add_argument("--json", action="store_true")
    p.add_argument("--catalog", help="catalog YAML (default: bundled)")
    p.set_defaults(func=cmd_sources)

    p = sub.add_parser("fetch", help="fetch a catalog source and load it")
    p.add_argument("source", help="catalog source key, e.g. nc-ncda-price-scanning")
    p.add_argument("--url", action="append", help="fetch this URL instead of discovering (repeatable)")
    p.add_argument("--limit", type=int, help="fetch at most N documents")
    p.add_argument("--dry-run", action="store_true", help="parse but do not load")
    p.add_argument("--out", help="write canonical CSV instead of loading")
    p.add_argument("--catalog", help="catalog YAML (default: bundled)")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("check-sources", help="fetch and parse each catalog source without loading")
    p.add_argument("--only", nargs="*", help="only these source keys")
    p.add_argument("--github", action="store_true", help="emit GitHub Actions annotations")
    p.add_argument("--strict", action="store_true", help="fail on any source failure, not only verified ones")
    p.add_argument("--catalog", help="catalog YAML (default: bundled)")
    p.set_defaults(func=cmd_check_sources)

    p = sub.add_parser("convert", help="convert an agency CSV/XLSX to canonical CSV using a mapping")
    p.add_argument("file")
    p.add_argument("--mapping", required=True, help="mapping YAML (see docs/adapters.md)")
    p.add_argument("--source-url", help="link stored on every record")
    p.add_argument("--out", help="output path (default: stdout)")
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("validate", help="check a canonical CSV without loading it")
    p.add_argument("file")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("import", help="load a canonical CSV (records-request data)")
    p.add_argument("file")
    p.add_argument("--title", help="what this file is, e.g. 'AZDA records request 2026-114 response'")
    p.add_argument("--url", help="where the file or the request can be seen (e.g. a MuckRock link)")
    p.add_argument("--jurisdiction", help="agency code for the source (default: from the rows)")
    p.add_argument("--kind", default="records_request", choices=["records_request", "published", "demo"])
    p.add_argument("--source-key", help="stable key for this source (default: import:<jurisdiction>)")
    p.add_argument("--namespace", help="record-id namespace (default: import:<jurisdiction>)")
    p.add_argument("--allow-errors", action="store_true", help="load valid rows even if some rows are invalid")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("geocode", help="geocode stores without coordinates (U.S. Census geocoder)")
    p.add_argument("--limit", type=int, default=500)
    p.set_defaults(func=cmd_geocode)

    p = sub.add_parser("export", help="write stores, inspections, jurisdictions and sources as CSV")
    p.add_argument("directory")
    p.set_defaults(func=cmd_export)

    p = sub.add_parser("demo", help="load the fictional demo dataset")
    p.add_argument("--write", metavar="PATH", help="write the demo dataset as canonical CSV instead")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("remove-source", help="delete a loaded source and its records")
    p.add_argument("source_id", type=int)
    p.set_defaults(func=cmd_remove_source)

    p = sub.add_parser("template", help="print the empty canonical CSV template")
    p.add_argument("--out")
    p.set_defaults(func=cmd_template)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except Exception as exc:
        if getattr(args, "debug", False):
            raise
        from .db import ConfigError

        if isinstance(exc, ConfigError | KeyError | ValueError | FileNotFoundError | CanonicalFormatError):
            print(f"error: {exc}", file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
