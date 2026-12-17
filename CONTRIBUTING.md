# Contributing to Scaleseal

Thanks for helping make inspection records public. The most valuable
contributions are **new sources** and **records-request data**; code and
design improvements are welcome too.

## Set up

```bash
make install          # .venv with both packages in editable mode
make demo             # PostGIS in Docker, schema, fictional demo data
make run              # http://localhost:8000
make test             # all tests against PostGIS
```

Without Docker, point `SCALESEAL_DATABASE_URL` and `SCALESEAL_TEST_DATABASE_URL`
at any PostgreSQL 14+ with PostGIS 3 and `pg_trgm`.

## Add a source

1. Add the agency to
   [`jurisdictions.yaml`](pipeline/src/scaleseal_pipeline/data/jurisdictions.yaml)
   if it is not there. Every contact field must come from the agency's own site;
   set `last_verified` when you check one.
2. Table-shaped sources (CKAN, Socrata, a CSV at a URL) need only an entry in
   [`catalog.yaml`](pipeline/src/scaleseal_pipeline/data/catalog.yaml).
3. Anything else gets an adapter: see [docs/adapters.md](docs/adapters.md). Keep
   `parse()` a pure function of the document and test it against a saved copy
   of a real document in `pipeline/tests/fixtures/`.
4. Run `scaleseal check-sources --only <key>` to confirm it parses the live source,
   then mark it `status: verified`.

## Share records-request data

Open a [records-request data issue](https://github.com/lobojoel2003/Scaleseal/issues/new?template=records-request-data.yml)
with the files as the agency sent them. If you want to load them yourself, see
[docs/canonical-format.md](docs/canonical-format.md) and `scaleseal convert`.

## Ground rules

- **Never infer a failure.** A record is a failure only if the agency says so,
  or its numbers exceed the agency's own published limit.
- **Every record links to its source.** No source, no record.
- **Fictional data stays labeled.** Demo records use invented store names and
  load with source kind `demo`.
- Keep the web app free of third-party scripts and trackers.

## Versioning and releases

Scaleseal follows [Semantic Versioning](https://semver.org). See
[docs/releasing.md](docs/releasing.md).

## Licensing

Contributions to `pipeline/` are licensed under Apache-2.0 and contributions to
`web/` (and the rest of the repository) under AGPL-3.0-or-later, matching the
license files in those folders.
