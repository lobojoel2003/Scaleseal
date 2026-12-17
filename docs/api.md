# API and downloads

Every Scaleseal instance serves its data three ways. No key is needed.

| | Use it for |
|---|---|
| `/downloads/*.csv` | bulk analysis in a spreadsheet, R, pandas |
| `/api/v1/*` | applications and incremental syncs (JSON) |
| `/api/docs` | interactive documentation (OpenAPI at `/api/openapi.json`) |

Please cite the agency that produced each record and link its `source_url`.

## CSV downloads

| Path | Rows |
|---|---|
| `/downloads/inspections.csv` | every inspection and penalty, joined to its store and source |
| `/downloads/stores.csv` | every store with its current status and counts |
| `/downloads/stores/{id}.csv` | one store's records |
| `/downloads/jurisdictions.csv` | the agency directory |
| `/downloads/template.csv` | empty canonical template for records-request data |

`inspections.csv` accepts `jurisdiction`, `state`, `type`
(`price_verification`, `fuel_dispenser`, `scale`, `package`, `other`), `result`
(`pass`, `fail`, `unknown`), `record_type` (`inspection`, `penalty`), `since`
and `until` (`YYYY-MM-DD`). `stores.csv` accepts `state` and `status`
(`failing`, `mixed`, `passing`, `unknown`).

```bash
curl -o nc-failed-price-checks.csv \
  "http://localhost:8000/downloads/inspections.csv?jurisdiction=NC&type=price_verification&result=fail"
```

Columns of `inspections.csv`: `id, store_id, store_name, chain, store_number,
address, city, state, zip, county, latitude, longitude, jurisdiction_code,
record_type, inspection_date, date_precision, inspection_type, inspection_stage,
result, items_checked, overcharges, undercharges, overcharge_rate,
devices_tested, devices_rejected, seal_status, penalty_amount, notes,
source_url, source_record_id, source_title, source_kind`.

## JSON API

```
GET /api/v1/meta                       version, build number, totals
GET /api/v1/stores                     search: q, state, status, chain, bbox, limit, offset
GET /api/v1/stores/{id}                one store, its plain-words summary and offices
GET /api/v1/stores/{id}/inspections    its full record, newest first
GET /api/v1/inspections                all records: filters as for the CSV, plus store_id;
                                       pages by id with after_id and limit (≤ 1000)
GET /api/v1/map.geojson                stores as GeoJSON points: bbox, status
GET /api/v1/jurisdictions              agencies, contacts, coverage
GET /api/v1/jurisdictions/{code}
GET /api/v1/sources                    every document loaded, with its SHA-256
```

Lists return `{"data": [...], "total": n, "next": "<url or null>"}`. Follow
`next` until it is `null`. `/api/v1/inspections` pages by record id, so a full
sync is stable even while new data is loading:

```python
import httpx

url = "http://localhost:8000/api/v1/inspections?jurisdiction=NC&limit=1000"
while url:
    page = httpx.get(url).json()
    for record in page["data"]:
        ...
    url = page["next"]
```

The summary sentences returned by `/api/v1/stores/{id}` carry `refs`: the ids
of the records each sentence rests on.

```json
{
  "text": "Failed 3 of the last 4 price checks.",
  "refs": [168, 167, 166, 165],
  "tone": "bad"
}
```

## Versioning

The API path carries its major version (`/api/v1`). Fields may be added within
v1; nothing is removed or renamed without a new major version. The running
build is reported by `/api/v1/meta`, `/healthz` and the `X-Scaleseal-Version`
response header (`1.0.0+build.42.abc1234`).
