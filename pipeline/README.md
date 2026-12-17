# scaleseal-pipeline

The ingestion half of [Scaleseal](https://github.com/lobojoel2003/Scaleseal): it
collects weights-and-measures inspection results (price-scanner checks,
fuel-pump tests, scale tests and the fines that follow) from the places states
and counties publish them, converts every source to one canonical record
format, and loads the records into PostgreSQL + PostGIS.

```bash
pip install scaleseal-pipeline
export SCALESEAL_DATABASE_URL=postgresql://scaleseal:scaleseal@localhost/scaleseal
scaleseal migrate                       # schema + jurisdiction directory
scaleseal sources                       # what can be fetched
scaleseal fetch nc-ncda-price-scanning  # fetch, parse and load a source
scaleseal convert response.xlsx --mapping az.yaml --out az.csv   # records-request data
scaleseal import az.csv --title "AZDA records request response"
scaleseal geocode                       # fill in coordinates (U.S. Census geocoder)
```

See the [main README](https://github.com/lobojoel2003/Scaleseal#readme), the
[canonical format](https://github.com/lobojoel2003/Scaleseal/blob/main/docs/canonical-format.md)
and the [adapter guide](https://github.com/lobojoel2003/Scaleseal/blob/main/docs/adapters.md).

Licensed under the Apache License, Version 2.0.
