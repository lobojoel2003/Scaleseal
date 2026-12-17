import csv
import io

import pytest

pytestmark = pytest.mark.usefixtures("client")


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.text
    assert "Did your store pass its last price check?" in html
    assert "Demo data." in html
    assert "v1.0.0 · build 42 · 0123456" in html
    assert response.headers["x-scaleseal-version"] == "1.0.0+build.42.0123456"


def test_security_headers(client):
    headers = client.get("/").headers
    assert "script-src 'self';" in headers["content-security-policy"]
    assert "unsafe-inline" not in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["x-frame-options"] == "DENY"


def test_store_page_has_plain_words_with_links(client, showcase_id):
    html = client.get(f"/stores/{showcase_id}").text
    assert "Failed 3 of the last 4 price checks." in html
    assert 'href="#r' in html and 'id="r' in html
    assert "Overcharge rate at each price check" in html
    assert "fictional demo record" in html
    assert 'id="chart-data"' in html


def test_unknown_store_and_page_return_404(client):
    assert client.get("/stores/000000000000").status_code == 404
    assert client.get("/stores/not-a-store").status_code == 404
    response = client.get("/nope")
    assert response.status_code == 404 and "find that page" in response.text
    assert client.get("/api/v1/stores/000000000000").json() == {"detail": "store not found"}


@pytest.mark.parametrize(
    "path",
    [
        "/search",
        "/search?q=raleigh",
        "/search?status=failing&state=NC",
        "/search?page=2",
        "/jurisdictions",
        "/jurisdictions/NC",
        "/jurisdictions/WY",
        "/records-request",
        "/records-request?jurisdiction=NC",
        "/data",
        "/about",
        "/robots.txt",
        "/api/docs",
        "/api/openapi.json",
        "/static/css/app.css",
        "/static/js/map.js",
    ],
)
def test_pages_render(client, path):
    assert client.get(path).status_code == 200


def test_search_finds_and_filters(client):
    html = client.get("/search?q=penny+wise&state=NC").text
    assert "Penny Wise Dollar" in html
    assert "0 stores" in client.get("/search?q=zzzz-no-such-store").text


def test_report_flow_builds_a_letter(client, showcase_id):
    form = client.get(f"/stores/{showcase_id}/report").text
    assert "Write my report" in form
    response = client.post(
        f"/stores/{showcase_id}/report",
        data={
            "problem": "price",
            "visit_date": "2026-12-01",
            "shelf_price": "3.50",
            "charged_price": "4.25",
            "details": "<b>hi</b>",
        },
    )
    assert response.status_code == 200
    assert "Your report is ready" in response.text
    assert "Price charged: $4.25" in response.text
    assert "&lt;b&gt;hi&lt;/b&gt;" in response.text  # escaped, never rendered as HTML
    assert f"https://scaleseal.example/stores/{showcase_id}" in response.text


def test_records_request_flow(client):
    response = client.post(
        "/records-request", data={"jurisdiction": "AZ", "types": ["scale"], "start": "2026-01-01", "end": "2026-06-30"}
    )
    assert response.status_code == 200
    assert "Arizona Public Records Law (A.R.S. § 39-121 et seq.)" in response.text
    assert "scale tests conducted between Jan 1, 2026 and Jun 30, 2026" in response.text
    assert client.post("/records-request", data={"jurisdiction": "ZZ"}).status_code == 404


def test_api_meta_and_stores(client):
    meta = client.get("/api/v1/meta").json()
    assert meta["build"] == {
        "version": "1.0.0",
        "build_number": "42",
        "git_sha": "0123456789abcdef",
        "build_date": "2026-12-17",
    }
    assert meta["stores"] == 60 and meta["has_demo_data"] is True
    page = client.get("/api/v1/stores", params={"state": "NC", "limit": 5}).json()
    assert page["total"] == 24 and len(page["data"]) == 5
    assert page["next"].startswith("https://scaleseal.example/api/v1/stores?") and "offset=5" in page["next"]
    assert client.get("/api/v1/stores", params={"bbox": "1,2,3"}).status_code == 422


def test_api_store_detail(client, showcase_id):
    detail = client.get(f"/api/v1/stores/{showcase_id}").json()
    assert detail["status"] == "failing"
    assert detail["summary"][0]["text"] == "Failed 3 of the last 4 price checks."
    assert detail["offices"][0]["code"] == "NC"
    records = client.get(f"/api/v1/stores/{showcase_id}/inspections").json()
    assert len(records) == 8
    assert {r["record_type"] for r in records} == {"inspection", "penalty"}
    assert records[1]["overcharge_rate"] == pytest.approx(0.06)


def test_api_inspections_keyset_paging(client):
    first = client.get("/api/v1/inspections", params={"jurisdiction": "NC", "limit": 10}).json()
    assert len(first["data"]) == 10
    second = client.get(first["next"].replace("https://scaleseal.example", "")).json()
    assert second["data"][0]["id"] > first["data"][-1]["id"]
    fails = client.get(
        "/api/v1/inspections", params={"type": "price_verification", "result": "fail", "limit": 1000}
    ).json()
    assert all(r["result"] == "fail" for r in fails["data"])
    assert client.get("/api/v1/inspections", params={"type": "laser"}).status_code == 422


def test_map_geojson(client):
    data = client.get("/api/v1/map.geojson").json()
    assert data["type"] == "FeatureCollection" and len(data["features"]) == 60
    failing = client.get("/api/v1/map.geojson", params={"status": "failing"}).json()
    assert failing["features"] and all(f["properties"]["status"] == "failing" for f in failing["features"])
    nc = client.get("/api/v1/map.geojson", params={"bbox": "-84.5,33.7,-75.3,36.7"}).json()
    assert 0 < len(nc["features"]) < 60


def test_jurisdictions_and_sources(client):
    jurisdictions = client.get("/api/v1/jurisdictions").json()
    assert len(jurisdictions) == 52
    assert client.get("/api/v1/jurisdictions/pa-allegheny").json()["county"] == "Allegheny"
    sources = client.get("/api/v1/sources").json()
    assert sources[0]["kind"] == "demo" and sources[0]["records"] == 793


def test_csv_downloads(client, showcase_id):
    response = client.get("/downloads/inspections.csv", params={"jurisdiction": "NC", "result": "fail"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert rows and all(r["jurisdiction_code"] == "NC" and r["result"] == "fail" for r in rows)
    assert "overcharge_rate" in rows[0] and "source_url" in rows[0]
    stores = list(csv.DictReader(io.StringIO(client.get("/downloads/stores.csv?status=failing").text)))
    assert stores and {s["status"] for s in stores} == {"failing"}
    one = list(csv.DictReader(io.StringIO(client.get(f"/downloads/stores/{showcase_id}.csv").text)))
    assert len(one) == 8
    assert client.get("/downloads/template.csv").text.startswith("record_type,source_record_id,jurisdiction")
    assert client.get("/downloads/stores/zzzzzzzzzzzz.csv").status_code == 404


def test_health(client):
    body = client.get("/healthz").json()
    assert body["status"] == "ok" and body["version"] == "1.0.0" and body["build_number"] == "42"
