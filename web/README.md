# scaleseal-web

The web half of [Scaleseal](https://github.com/lobojoel2003/Scaleseal): a map of
stores, a timeline of every inspection at each store with plain-words summaries
linked to source records, a complaint helper that addresses the right county or
state office, a records-request generator, open CSV downloads and a JSON API.

```bash
pip install scaleseal-web
export SCALESEAL_DATABASE_URL=postgresql://scaleseal:scaleseal@localhost/scaleseal
scaleseal migrate && scaleseal demo     # schema and fictional demo data
scaleseal-web --host 0.0.0.0 --port 8000
```

Licensed under the GNU Affero General Public License v3.0 or later. If you run a
modified version as a network service, you must offer its source to its users.
