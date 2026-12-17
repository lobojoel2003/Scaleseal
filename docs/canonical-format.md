# The Scaleseal canonical format

Every source, whether a state's open-data table, a press release or a
spreadsheet sent in response to a public records request, ends up as rows of
one CSV format. If you can put data in this format, Scaleseal can load it:

```bash
scaleseal validate my-records.csv      # check it
scaleseal import my-records.csv --title "AZDA records request 2026-114 response" \
    --url https://www.muckrock.com/... --jurisdiction AZ
```

Download an empty template from any running instance at
`/downloads/template.csv`, or print one with `scaleseal template`. The fictional
[demo dataset](../pipeline/src/scaleseal_pipeline/data/demo-inspections.csv)
is a complete worked example.

## One row per event

A row is either an **inspection** (`record_type=inspection`) or a **penalty**
(`record_type=penalty`). A fine that followed an inspection is its own row with
the same store and the fine's date. Stores are not listed separately: each row
carries the store's name and address, and Scaleseal matches rows to stores.

## Columns

Encoding UTF-8, comma-separated, header row required. Column order does not
matter and unknown columns are ignored.

| Column | Required | Meaning |
|---|---|---|
| `record_type` | yes | inspection or penalty |
| `source_record_id` | yes | ID that is unique within this source (inspection number, row number, permit + date) |
| `jurisdiction` | yes | Scaleseal jurisdiction code of the agency, e.g. NC or PA-ALLEGHENY |
| `store_name` | yes | Store name as the agency wrote it |
| `store_number` |  | Chain store number, if any |
| `chain` |  | Chain or brand, if any |
| `address` |  | Street address |
| `city` |  | City or town |
| `state` | yes | Two-letter state code |
| `zip` |  | ZIP code |
| `county` |  | County name without the word County |
| `latitude` |  | WGS84 latitude, if the agency gives one |
| `longitude` |  | WGS84 longitude, if the agency gives one |
| `inspection_date` | yes | YYYY-MM-DD (for penalties: the date the fine was paid or announced) |
| `date_precision` |  | day (default) or month when the source gives only the month |
| `inspection_type` | yes | price_verification, fuel_dispenser, scale, package or other |
| `inspection_stage` |  | initial, follow_up or reinspection, if known |
| `result` |  | pass, fail or unknown |
| `items_checked` |  | Price checks: number of items scanned |
| `overcharges` |  | Price checks: items that rang up higher than the posted price |
| `undercharges` |  | Price checks: items that rang up lower than the posted price |
| `devices_tested` |  | Pump or scale tests: devices tested |
| `devices_rejected` |  | Pump or scale tests: devices rejected or taken out of service |
| `seal_status` |  | Scale or pump seal outcome, e.g. sealed, rejected, red-tagged |
| `penalty_amount` |  | Penalties: amount in US dollars |
| `notes` |  | Free text from the record |
| `source_url` |  | Link to the record or the document it came from |

## Rules

- **`source_record_id` is the record's identity.** Use the agency's own
  inspection number when there is one. Loading the same id again updates the
  record instead of duplicating it, so a newer records-request response that
  repeats old rows is safe to load. Ids are namespaced by jurisdiction on import
  (override with `--namespace`).
- **Results come from the agency.** Use `fail` only when the record says the
  store failed, or when its numbers exceed the agency's own published limit
  (record that in `notes`). Otherwise use `unknown`.
- **Don't invent days.** If the source gives only a month, use the first of the
  month and set `date_precision=month`.
- **Counts must add up.** `overcharges + undercharges <= items_checked` and
  `devices_rejected <= devices_tested`; the loader rejects rows that break this.
- **Every row links back.** `source_url` should point to the record itself, the
  document it came from, or the public records request that produced it.
- `latitude`/`longitude` are optional; stores without them are geocoded with the
  U.S. Census geocoder (`scaleseal geocode`).

## Converting an agency spreadsheet

Agencies rarely use these headers. `scaleseal convert` maps common header names
automatically (for example `Business Name`, `Insp Date`, `Device Type`,
`# Rejected`, `Status`) and accepts a small mapping file for the rest:

```yaml
# az-response.yaml
jurisdiction: AZ
state: AZ                    # used when the file has no state column
columns:                     # canonical field: header in the agency's file
  store_name: DBA
  inspection_date: Date Inspected
  source_record_id: Inspection No
values:                      # translate agency codes
  result: { "S": pass, "U": fail }
  inspection_type: { "PV": price_verification, "RMFD": fuel_dispenser }
defaults:
  inspection_type: price_verification
price_fail_threshold: 0.02   # only if the agency publishes this limit
source_url: https://agency.example/inspections/{id}
```

```bash
scaleseal convert response.xlsx --mapping az-response.yaml --out az.csv
scaleseal validate az.csv && scaleseal import az.csv --title "AZDA response, Dec 2026"
```

Rows that cannot be read are reported with their row numbers and skipped. A row
with both inspection results and a fine becomes two records.
