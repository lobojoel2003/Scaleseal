from __future__ import annotations

import io
import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def db_url() -> str:
    url = os.environ.get("SCALESEAL_TEST_DATABASE_URL")
    if not url:
        pytest.skip("SCALESEAL_TEST_DATABASE_URL is not set")
    return url


@pytest.fixture(scope="session")
def demo_db(db_url: str) -> str:
    """A test database holding the fictional demo dataset."""
    import psycopg

    from scaleseal_pipeline.adapters.base import SourceDocument
    from scaleseal_pipeline.canonical import read_csv
    from scaleseal_pipeline.cli import demo_csv_text
    from scaleseal_pipeline.db import load_records, migrate, sync_jurisdictions
    from scaleseal_pipeline.directory import load_jurisdictions

    with psycopg.connect(db_url) as conn:
        conn.execute(
            "DROP MATERIALIZED VIEW IF EXISTS store_status;"
            "DROP TABLE IF EXISTS inspections, stores, sources, jurisdictions, geocode_cache, schema_migrations CASCADE"
        )
        conn.commit()
        migrate(conn)
        sync_jurisdictions(conn, load_jurisdictions())
        text = demo_csv_text()
        load_records(
            conn,
            source_key="demo",
            adapter_key="canonical-csv",
            document=SourceDocument(
                url="https://example.org/demo", title="Demo (fictional)", content=text.encode(), kind="demo"
            ),
            records=read_csv(io.StringIO(text)).records,
        )
    return db_url


@pytest.fixture(scope="session")
def client(demo_db: str) -> Iterator[TestClient]:
    from scaleseal_web.app import create_app
    from scaleseal_web.config import BuildInfo, Settings

    settings = Settings(
        database_url=demo_db,
        base_url="https://scaleseal.example",
        tile_url="",
        build=BuildInfo(version="1.0.0", build_number="42", git_sha="0123456789abcdef", build_date="2026-12-17"),
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def showcase_id(demo_db: str) -> str:
    import psycopg

    with psycopg.connect(demo_db) as conn:
        row = conn.execute("SELECT store_id FROM inspections WHERE source_record_id = 'demo-nc-000-001'").fetchone()
    assert row is not None
    return str(row[0])
