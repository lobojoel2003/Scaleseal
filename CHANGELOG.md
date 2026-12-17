# Changelog

All notable changes to Scaleseal are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html). The version lives
in [`VERSION`](VERSION); `python scripts/version.py bump <part>` updates every
copy of it and opens a new section here.

## [Unreleased]

## [1.0.0] - 2026-12-17

First public release.

### Pipeline (`scaleseal-pipeline`, Apache-2.0)

- Canonical record format for inspections and penalties, with a published CSV
  specification and template, so records-request data loads exactly like data
  states publish.
- Adapters: North Carolina NCDA&CS quarterly price-scanning penalty releases;
  generic CKAN, Socrata and fixed-URL tables (Allegheny County, PA via WPRDC is
  configured); any CSV or Excel file through a column mapping with automatic
  header matching.
- Address normalization and store matching across sources; stable store ids.
- PostgreSQL + PostGIS schema with migrations, an idempotent loader that
  updates records in place, a `store_status` materialized view, and source
  provenance (SHA-256 of every document loaded).
- U.S. Census geocoder with a cache.
- `scaleseal` CLI: `migrate`, `sources`, `fetch`, `check-sources`, `convert`,
  `validate`, `import`, `geocode`, `export`, `demo`, `remove-source`, `template`.
- Directory of all 50 state weights-and-measures programs plus D.C., with each
  state's public records law, and Allegheny County.
- A fictional, clearly labeled demo dataset.

### Web (`scaleseal-web`, AGPL-3.0-or-later)

- Map of stores colored by status, with filters and a states basemap that works
  without third-party tiles.
- Store pages with a plain-words summary ("Failed 3 of the last 4 price
  checks") whose every sentence links to the numbered records behind it, an
  overcharge-rate chart with the agency's limit, and a full timeline linking each
  record to its source document.
- Complaint helper that addresses the county or state office responsible for the
  store and hands the person a ready-to-send report (nothing is stored).
- Records-request generator that cites the state's public records law and starts
  the date range where Scaleseal's data ends.
- Open CSV downloads (streamed with `COPY`) and a JSON API (`/api/v1`) with
  OpenAPI docs at `/api/docs`.
- Strict Content Security Policy, no third-party scripts, dark mode.

### Project

- Docker images for the pipeline and the web app, published to GHCR;
  `docker compose` stack with PostGIS.
- CI on every push (lint, types, tests on Python 3.11–3.13 against PostGIS,
  Docker build and smoke test), CodeQL, Dependabot, a weekly live-source health
  check, and a tag-driven release workflow with build numbers.

[Unreleased]: https://github.com/lobojoel2003/Scaleseal/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/lobojoel2003/Scaleseal/releases/tag/v1.0.0
