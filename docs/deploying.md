# Deploying Scaleseal

Scaleseal is two containers and a database:

- **`ghcr.io/lobojoel2003/scaleseal-web`**: the web app on port 8000.
- **`ghcr.io/lobojoel2003/scaleseal-pipeline`**: the `scaleseal` CLI, run on a
  schedule to fetch sources and on demand to import records-request data.
- **PostgreSQL 14+ with PostGIS 3** and the `pg_trgm` extension.

Images are tagged `1.0.0`, `1.0`, `1`, `latest`, `1.0.0-build.N` and `sha-<commit>`
for releases, and `edge` for the latest commit on `main`. Pin a full version in
production.

## Quick start with Docker Compose

```bash
git clone https://github.com/lobojoel2003/Scaleseal.git && cd Scaleseal
docker compose up -d                         # PostGIS, migrations, web on :8000
docker compose run --rm pipeline demo        # optional: fictional demo data
docker compose run --rm pipeline fetch nc-ncda-price-scanning
docker compose run --rm pipeline geocode
```

## Configuration

| Variable | Default | |
|---|---|---|
| `SCALESEAL_DATABASE_URL` | — | PostgreSQL URL (required). `DATABASE_URL` also works. |
| `SCALESEAL_BASE_URL` | `http://localhost:8000` | Public URL, used in letters and API `next` links |
| `SCALESEAL_SITE_NAME` | `Scaleseal` | Shown in the header and titles |
| `SCALESEAL_TILE_URL` | OpenStreetMap | Map tiles. Set it empty to use the built-in state outlines only. |
| `SCALESEAL_TILE_ATTRIBUTION` | OpenStreetMap credit | HTML attribution for your tiles |
| `SCALESEAL_SOURCE_URL` | this repository | Link to the source code you run (AGPL §13) |
| `SCALESEAL_POOL_MIN` / `_MAX` | `1` / `10` | Database pool size per worker |
| `WEB_CONCURRENCY` | `2` in the image | Uvicorn workers |
| `FORWARDED_ALLOW_IPS` | `*` in the image | Proxies trusted for `X-Forwarded-*` |
| `SCALESEAL_USER_AGENT` | `Scaleseal/<version> (+repo)` | User agent for fetching sources |

The OpenStreetMap tile servers are for light use only. For a busy public site,
use a tile provider you have an agreement with, or set `SCALESEAL_TILE_URL=`.

## Keeping data fresh

Run the pipeline on a schedule, for example nightly:

```bash
scaleseal fetch nc-ncda-price-scanning
scaleseal fetch pa-allegheny-wprdc
scaleseal geocode --limit 2000
```

Each run is idempotent: unchanged records are updated in place and the
`store_status` view is refreshed in the same transaction.

## Behind a reverse proxy

Terminate TLS at the proxy and forward to port 8000. Static files under
`/static/` are served with a one-week cache and versioned URLs. Add rate
limiting for `/downloads/` and `/api/` at the proxy if you expect heavy use.

## AGPL

The web app is AGPL-3.0-or-later. If you modify it and let people use it over a
network, you must offer them the source of your version: set
`SCALESEAL_SOURCE_URL` to where it is published (the footer links to it).
