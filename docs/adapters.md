# Writing a source adapter

An adapter knows one publisher: where its documents are (`discover`) and how
to turn one document into canonical records (`parse`). Everything else, from
fetching to matching stores and loading, is shared.

```
discover(client) ──► [url, url, ...]
fetch(client, url) ──► SourceDocument(url, content bytes, sha256, retrieved_at)
parse(document) ──► ParseReport(records=[Record, ...], warnings=[...])
                        │
                        ▼
load_records(...)  upsert stores by normalized address, upsert records by id,
                   refresh store_status, remember the document's SHA-256
```

## No code needed for tables

If the publisher offers a table (CKAN, Socrata, or a CSV/XLSX at a URL), add an
entry to [`catalog.yaml`](../pipeline/src/scaleseal_pipeline/data/catalog.yaml):

```yaml
- key: xx-example-county
  adapter: socrata            # or ckan, csv-url
  jurisdiction: XX-EXAMPLE    # must exist in jurisdictions.yaml
  title: Example County weights and measures inspections
  homepage: https://data.example.gov/d/abcd-1234
  status: unverified
  options:
    domain: data.example.gov
    dataset: abcd-1234
    mapping:                  # same keys as a `scaleseal convert` mapping
      jurisdiction: XX-EXAMPLE
      state: XX
      county: Example
      values:
        result: { "C": pass, "NC": fail }
```

Headers are matched to canonical fields automatically through a synonym list
(`SYNONYMS` in [`tabular.py`](../pipeline/src/scaleseal_pipeline/adapters/tabular.py));
name a column explicitly under `columns:` only when the automatic match is wrong.

## Code adapters

For prose, PDFs or search tools, subclass `Adapter`:

```python
from scaleseal_pipeline.adapters.base import Adapter, ParseReport, SourceDocument, register
from scaleseal_pipeline.models import InspectionType, Record, RecordType, Result, StoreRef


@register
class ExampleAdapter(Adapter):
    key = "xx-example"
    title = "Example State price-check results"
    jurisdiction = "XX"
    homepage = "https://agency.example.gov/inspections"

    def discover(self, client):
        return ["https://agency.example.gov/inspections/2026.html"]

    def parse(self, document: SourceDocument) -> ParseReport:
        report = ParseReport()
        for row in ...:  # read document.content
            report.records.append(
                Record(
                    record_type=RecordType.INSPECTION,
                    source_record_id=row.id,  # stable across re-fetches
                    jurisdiction="XX",
                    store=StoreRef(name=row.name, state="XX", address=row.street, city=row.city),
                    inspection_date=row.date,
                    inspection_type=InspectionType.PRICE_VERIFICATION,
                    result=Result.FAIL if row.failed else Result.PASS,
                    items_checked=row.items,
                    overcharges=row.over,
                    source_url=document.url,
                )
            )
        return report
```

Import the module in `adapters/__init__.py`, add a catalog entry, and add tests
that parse a saved copy of a real document from `pipeline/tests/fixtures/`.

### Rules for parsers

- `parse()` must not touch the network or the database.
- Prefer a warning to a guess. If a value cannot be read, skip the record and
  say why in `report.warnings`.
- Keep the source's words: put the sentence or row a record came from in
  `notes` so readers can check the numbers.
- Make `source_record_id` stable, so re-running a fetch updates records instead
  of duplicating them.
- Link precisely. The North Carolina adapter appends a text fragment
  (`#:~:text=Store%20Name`) so the link scrolls to the store in the release.

## The North Carolina adapter

[`nc_ncda.py`](../pipeline/src/scaleseal_pipeline/adapters/nc_ncda.py) reads the
NCDA&CS Standards Division's quarterly releases naming stores fined for
price-scanning errors. For each store paragraph it records the fine (dated on
the release) and each inspection sentence ("An initial inspection in March
found 4 overcharges in a 50-item lot") as a month-precision price check. A check
is a failure when the sentence says so or when its overcharge rate is above
NCDA&CS's 2% limit.

## Checking live sources

```bash
scaleseal check-sources                 # every catalog source, JSON report
scaleseal check-sources --only nc-ncda-price-scanning
```

The [Source health workflow](../.github/workflows/source-health.yml) runs this
every Monday and annotates the run with record counts and samples. A source
marked `verified` that stops parsing fails the run, so format changes at the
publisher are noticed quickly.
