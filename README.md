<p align="center">
  <img src="docs/images/banner.svg" alt="Scaleseal: public records of scale, pump and price scanner inspections" width="860">
</p>

<p align="center">
  <a href="https://github.com/lobojoel2003/Scaleseal/actions/workflows/ci.yml"><img src="https://github.com/lobojoel2003/Scaleseal/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="https://github.com/lobojoel2003/Scaleseal/releases/latest"><img src="https://img.shields.io/github/v/release/lobojoel2003/Scaleseal?sort=semver&amp;label=release" alt="Latest release"></a>
  <a href="https://github.com/lobojoel2003/Scaleseal/actions/workflows/codeql.yml"><img src="https://github.com/lobojoel2003/Scaleseal/actions/workflows/codeql.yml/badge.svg?branch=main" alt="CodeQL"></a>
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-3776ab" alt="Python 3.11 to 3.13">
  <a href="web/LICENSE"><img src="https://img.shields.io/badge/web-AGPL--3.0-14213d" alt="Web app: AGPL-3.0"></a>
  <a href="pipeline/LICENSE"><img src="https://img.shields.io/badge/pipeline-Apache--2.0-b8862b" alt="Pipeline: Apache-2.0"></a>
</p>

**Scaleseal** gathers the weights-and-measures inspection results that states and
counties publish (price-scanner checks, fuel-pump tests, scale tests and the
fines that follow), loads records-request data in the same format, and shows
each store's history on a map. Search a store and read, in plain words, whether
it failed its recent price checks, with every claim linked to the record and
the source document behind it.

<p align="center">
  <img src="docs/images/screenshot-home.png" alt="Scaleseal home page: search box, totals, and a map of stores colored by status" width="900">
</p>

## Contents

- [Why](#why) · [What it does](#what-it-does) · [Quick start](#quick-start)
- [Sources](#sources) · [Records requests](#records-requests) · [Data and API](#data-and-api)
- [Architecture](#architecture) · [Development](#development) · [Versioning, builds and releases](#versioning-builds-and-releases)
- [CI/CD](#cicd) · [Repository layout](#repository-layout) · [License](#license)

## Why

Weights-and-measures inspectors test store scales, fuel pumps and price
scanners, but most results sit in state databases or come out only through
public records requests. Shoppers can't see whether their store failed its last
price check, and reporters build their own datasets one request at a time.

- On October 26, 2026, the FTC and 20 states sued Dollar General for charging
  more at the register than on the shelf, after nearly 30,000 consumer
  complaints; a Guardian review had found more than 4,300 failed government
  inspections in 23 states
  ([Fortune](https://fortune.com/2026/10/28/dollar-general-ftc-lawsuit-overcharging-shelf-prices/)).
- North Carolina fined 19 stores in the third quarter of 2026 alone, failing any
  store whose overcharge rate topped 2% on a 50-item check
  ([NCDA&CS](https://www.ncagr.gov/news/press-releases/2026/10/19/19-stores-pay-fines-price-scanning-errors)).
- Wisconsin tested 33,436 scanner items in 2025, with 95.4% total accuracy
  ([Wisconsin DATCP](https://datcp.wi.gov/Documents2/WMStats2025.pdf)).

Some states run their own search, such as Arizona's inspection database, but
even Arizona asks for a public records request to get a list for a period
([Arizona](https://azda.gov/node/139)). Existing open-source efforts are
one-county maps or one-off pipelines. Scaleseal is one format, one loader and
one site for all of them.

## What it does

<table>
<tr>
<td width="50%" valign="top">

**A timeline for every store.** Price checks with overcharge rates, pump tests,
scale seals and fines, newest first. Each record shows the agency's own words
and links to the document it came from.

**Plain words, with receipts.** "Failed 3 of the last 4 price checks." Every
sentence carries numbered links to the records it rests on. Scaleseal never
grades a store itself: a check is a failure only when the agency says so or its
numbers exceed the agency's published limit.

</td>
<td width="50%" valign="top">
<img src="docs/images/screenshot-store.png" alt="Store page with plain-words summary, chart and timeline">
</td>
</tr>
<tr>
<td width="50%" valign="top">
<img src="docs/images/screenshot-chart.png" alt="Overcharge rate per price check with the agency's 2% limit as a dashed line">
</td>
<td width="50%" valign="top">

**The numbers at a glance.** Overcharge rate at each price check against the
agency's limit, with hover and keyboard tooltips and a table view.

**A map of every store**, colored by status (failing, mixed, passing), with a
built-in state basemap so it works with no third-party tiles at all.

</td>
</tr>
<tr>
<td width="50%" valign="top">

**Report a problem to the right office.** The complaint button works out which
county or state office inspects the store and drafts a short report the shopper
sends from their own email or the agency's form. Nothing they type is stored.

**Ask for the missing data.** The records-request generator drafts a request
that cites the state's public records law and starts the date range where
Scaleseal's data for that agency ends.

</td>
<td width="50%" valign="top">
<img src="docs/images/screenshot-complaint.png" alt="A drafted complaint addressed to the state's weights and measures division">
</td>
</tr>
</table>

**Open data for reporters.** Every record downloads as CSV, filtered by agency,
state, inspection type, result and date, and the same data is available as a
JSON API with OpenAPI docs. Each loaded document is listed with the SHA-256 of
the exact bytes read.

<details>
<summary><strong>More screenshots</strong>: records-request generator, data and API page</summary>
<br>
<img src="docs/images/screenshot-records-request.png" alt="Records-request generator with the date range starting where the data ends">
<img src="docs/images/screenshot-data.png" alt="Downloads, API summary and the list of loaded sources with checksums">
</details>

> [!NOTE]
> The screenshots show the **fictional demo dataset** that ships with Scaleseal
> (store names and addresses are invented; see [docs/demo-data.md](docs/demo-data.md)).
> A running instance shows a banner whenever demo data is loaded.

## Quick start

With Docker:

```bash
git clone https://github.com/lobojoel2003/Scaleseal.git
cd Scaleseal
docker compose up -d                       # PostGIS + migrations + web app
docker compose run --rm pipeline demo      # optional: fictional demo data
open http://localhost:8000
```

Load real data:

```bash
docker compose run --rm pipeline sources                       # what can be fetched
docker compose run --rm pipeline fetch nc-ncda-price-scanning  # fetch, parse, load
docker compose run --rm pipeline geocode                       # coordinates via the U.S. Census geocoder
```

Released images are on GHCR: `ghcr.io/lobojoel2003/scaleseal-web` and
`ghcr.io/lobojoel2003/scaleseal-pipeline` (tags `1.0.0`, `1.0`, `1`, `latest`,
`edge`). See [docs/deploying.md](docs/deploying.md) for configuration.

## Sources

| Source | Jurisdiction | Adapter | What it yields |
|---|---|---|---|
| NCDA&CS quarterly price-scanning penalty releases | North Carolina | `nc-ncda-price-scanning` | fines, and each initial and follow-up price check with items, overcharges and month |
| WPRDC open data (CKAN) | Allegheny County, PA | `ckan` + mapping | county inspection table |
| Any CKAN or Socrata dataset, or a CSV at a URL | any | `ckan`, `socrata`, `csv-url` | configured in [`catalog.yaml`](pipeline/src/scaleseal_pipeline/data/catalog.yaml), no code |
| Records-request responses (CSV or Excel) | any | `tabular` / `canonical-csv` | whatever the agency released |

Live sources are checked every week by the
[Source health](.github/workflows/source-health.yml) workflow; a source is
marked `verified` in the catalog once that check parses it. The
[agency directory](pipeline/src/scaleseal_pipeline/data/jurisdictions.yaml)
covers all 50 states and D.C., with each state's public records law; entries
show an "unverified" note until a contributor checks them against the agency's
site.

Adding a source is usually a few lines of YAML; see
[docs/adapters.md](docs/adapters.md).

## Records requests

Records-request data goes through the same canonical format as everything else
([specification](docs/canonical-format.md)):

```bash
scaleseal convert response.xlsx --mapping az.yaml --out az.csv   # agency headers -> canonical
scaleseal validate az.csv                                        # row-by-row problems
scaleseal import az.csv --title "AZDA records request response, Dec 2026" --url https://...
```

`convert` recognizes common headers on its own (`Business Name`, `Insp Date`,
`Device Type`, `# Rejected`, `Status`, ...) and skips title rows above the
header. Re-importing a newer response that repeats old rows updates them
instead of duplicating them.

## Data and API

| | |
|---|---|
| `/downloads/inspections.csv` | every inspection and fine; filters `jurisdiction`, `state`, `type`, `result`, `record_type`, `since`, `until` |
| `/downloads/stores.csv` | stores with current status |
| `/api/v1/stores`, `/api/v1/stores/{id}` | search; one store with its plain-words summary |
| `/api/v1/inspections` | all records, paged by id for stable syncs |
| `/api/v1/map.geojson` | stores as GeoJSON |
| `/api/docs` | interactive OpenAPI documentation |

Details and examples: [docs/api.md](docs/api.md).

## Architecture

<p align="center">
  <img src="docs/images/architecture.svg" alt="Sources flow through adapters into canonical records, are matched and geocoded, loaded into PostGIS, and served by the web app" width="900">
</p>

- **Pipeline** (`pipeline/`, Apache-2.0): Python adapters, the canonical
  format, address normalization and store matching, the PostGIS schema and
  migrations, and the `scaleseal` CLI.
- **Database**: PostgreSQL with PostGIS and `pg_trgm`. A `store_status`
  materialized view holds each store's headline facts and is refreshed in the
  same transaction as every load.
- **Web** (`web/`, AGPL-3.0): FastAPI with server-rendered pages, Leaflet, and
  a few hundred lines of vanilla JavaScript. No build step, no third-party
  scripts, a strict Content Security Policy, and dark mode.

## Development

```bash
make install        # .venv with both packages, editable
make demo           # PostGIS in Docker, schema, fictional demo data
make run            # http://localhost:8000 with auto-reload
make test           # full suite against PostGIS (no database needed: make test-unit)
make lint typecheck
```

Requirements: Python 3.11+, Docker (or any PostgreSQL 14+ with PostGIS 3).
See [CONTRIBUTING.md](CONTRIBUTING.md).

## Versioning, builds and releases

Scaleseal follows [Semantic Versioning](https://semver.org). The version lives
in [`VERSION`](VERSION) and [`scripts/version.py`](scripts/version.py) keeps
both packages, the web app's pin on the pipeline and the
[changelog](CHANGELOG.md) in step (CI fails if they disagree).

Every build carries a **build number** (the GitHub Actions run number) and the
commit. You can see them in the site footer, `/healthz`, `/api/v1/meta`, the
`X-Scaleseal-Version` header (`1.0.0+build.42.abc1234`), the image labels and
the image tags (`1.0.0-build.42`).

Releasing is one tag: `git tag -a v1.1.0 && git push origin v1.1.0`. The release
workflow verifies the tag, runs the tests, publishes multi-arch images and the
Python distributions, and creates the GitHub release from the changelog. See
[docs/releasing.md](docs/releasing.md).

## CI/CD

| Workflow | Runs on | Does |
|---|---|---|
| [CI](.github/workflows/ci.yml) | every push and pull request | version check, ruff, mypy, tests on Python 3.11 to 3.13 against PostGIS, Docker build and container smoke test; on `main`, publishes `edge` images to GHCR |
| [Release](.github/workflows/release.yml) | `v*.*.*` tags | verifies, tests, builds wheels and sdists, pushes `linux/amd64` + `linux/arm64` images, publishes the GitHub release with checksums |
| [CodeQL](.github/workflows/codeql.yml) | `main`, pull requests, weekly | Python and JavaScript security analysis |
| [Source health](.github/workflows/source-health.yml) | weekly, on demand | fetches and parses every live source; annotates the run |
| [Dependabot](.github/dependabot.yml) | weekly | pip, GitHub Actions and Docker updates |

## Repository layout

```
pipeline/                 scaleseal-pipeline (Apache-2.0)
  src/scaleseal_pipeline/
    adapters/             nc_ncda.py, tabular.py (CKAN, Socrata, CSV, Excel), canonical_csv.py
    data/                 jurisdictions.yaml, catalog.yaml, demo-inspections.csv
    migrations/           SQL schema
    canonical.py models.py normalize.py parsing.py db.py geocode.py cli.py
  tests/
web/                      scaleseal-web (AGPL-3.0)
  src/scaleseal_web/
    routes/               pages, api, downloads
    templates/ static/    Jinja templates, CSS, JS, vendored Leaflet and US state outlines
    summary.py letters.py queries.py app.py
  tests/
docs/                     format spec, adapter guide, API, deployment, releasing
scripts/version.py        version and changelog tooling
Dockerfile                targets: pipeline, web
docker-compose.yml        PostGIS + migrate + web (+ pipeline tool)
```

## License

- The ingestion pipeline (`pipeline/`) is licensed under the
  [Apache License 2.0](pipeline/LICENSE).
- The web app (`web/`) and the rest of this repository are licensed under the
  [GNU Affero General Public License v3.0 or later](LICENSE). If you run a
  modified version as a network service, offer its source to its users.
- Inspection records are public records published by the agencies named on each
  record. Vendored front-end libraries keep their own licenses:
  [Leaflet](web/src/scaleseal_web/static/vendor/leaflet/LICENSE) (BSD-2-Clause),
  [topojson-client](web/src/scaleseal_web/static/vendor/topojson/LICENSE) and
  [us-atlas](web/src/scaleseal_web/static/vendor/us-atlas/LICENSE) (ISC; state
  boundaries from the U.S. Census Bureau).
