"""Geocoding with the U.S. Census Bureau geocoder (free, no key, public domain).

Results are cached in ``geocode_cache`` so re-runs never repeat a lookup.
Stores whose coordinates came from the source or were set by hand are never
overwritten.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx
import psycopg

from .db import refresh_status

CENSUS_URL = "https://geocoding.geo.census.gov/geocoder/locations/onelineaddress"


@dataclass
class GeocodeStats:
    attempted: int = 0
    matched: int = 0
    cached: int = 0
    failed: int = 0


def oneline(address: str | None, city: str | None, state: str, zip_code: str | None) -> str | None:
    if not address:
        return None
    parts = [address, city, f"{state} {zip_code or ''}".strip()]
    return ", ".join(p for p in parts if p)


def census_geocode(client: httpx.Client, query: str) -> tuple[float, float, str] | None:
    response = client.get(CENSUS_URL, params={"address": query, "benchmark": "Public_AR_Current", "format": "json"})
    response.raise_for_status()
    matches = response.json().get("result", {}).get("addressMatches", [])
    if not matches:
        return None
    best = matches[0]
    coords = best["coordinates"]
    return float(coords["y"]), float(coords["x"]), str(best.get("matchedAddress", ""))


def geocode_missing(
    conn: psycopg.Connection[Any], client: httpx.Client, *, limit: int = 500, pause: float = 0.2
) -> GeocodeStats:
    stats = GeocodeStats()
    rows = conn.execute(
        "SELECT id, address, city, state, zip FROM stores WHERE geom IS NULL AND address IS NOT NULL "
        "ORDER BY updated_at DESC LIMIT %s",
        (limit,),
    ).fetchall()
    for store_id, address, city, state, zip_code in rows:
        query = oneline(address, city, state, zip_code)
        if not query:
            continue
        stats.attempted += 1
        cached = conn.execute("SELECT latitude, longitude FROM geocode_cache WHERE query = %s", (query,)).fetchone()
        if cached is not None:
            stats.cached += 1
            lat, lon = cached
        else:
            try:
                found = census_geocode(client, query)
            except (httpx.HTTPError, ValueError, KeyError):
                stats.failed += 1
                continue
            lat, lon, matched = found if found else (None, None, None)
            conn.execute(
                "INSERT INTO geocode_cache (query, latitude, longitude, matched, geocoder) "
                "VALUES (%s, %s, %s, %s, 'census') ON CONFLICT (query) DO NOTHING",
                (query, lat, lon, matched),
            )
            time.sleep(pause)
        if lat is None or lon is None:
            stats.failed += 1
            continue
        conn.execute(
            "UPDATE stores SET geom = ST_SetSRID(ST_MakePoint(%s, %s), 4326), geocode_source = 'census', "
            "updated_at = now() WHERE id = %s AND geom IS NULL",
            (lon, lat, store_id),
        )
        stats.matched += 1
    refresh_status(conn)
    conn.commit()
    return stats
