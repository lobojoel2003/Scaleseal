from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixtures() -> Path:
    return FIXTURES


@pytest.fixture
def db_url() -> str:
    url = os.environ.get("SCALESEAL_TEST_DATABASE_URL")
    if not url:
        pytest.skip("SCALESEAL_TEST_DATABASE_URL is not set")
    return url


@pytest.fixture
def conn(db_url: str) -> Iterator[Any]:
    """A connection to a freshly reset test database."""
    import psycopg

    from scaleseal_pipeline.db import migrate, sync_jurisdictions
    from scaleseal_pipeline.directory import load_jurisdictions

    with psycopg.connect(db_url) as reset:
        reset.execute(
            "DROP MATERIALIZED VIEW IF EXISTS store_status;"
            "DROP TABLE IF EXISTS inspections, stores, sources, jurisdictions, geocode_cache, schema_migrations CASCADE"
        )
        reset.commit()
    with psycopg.connect(db_url) as connection:
        migrate(connection)
        sync_jurisdictions(connection, load_jurisdictions())
        yield connection
