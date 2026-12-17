import httpx

from scaleseal_pipeline.adapters.tabular import CkanAdapter, SocrataAdapter


def test_ckan_discover_picks_matching_tabular_resources():
    payload = {
        "result": {
            "results": [
                {
                    "title": "Allegheny County Weights and Measures Inspections",
                    "resources": [
                        {"format": "CSV", "url": "https://data.example/inspections.csv"},
                        {"format": "PDF", "url": "https://data.example/dictionary.pdf"},
                    ],
                },
                {
                    "title": "Restaurant Inspections",
                    "resources": [{"format": "CSV", "url": "https://data.example/food.csv"}],
                },
            ]
        }
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/3/action/package_search"
        return httpx.Response(200, json=payload)

    adapter = CkanAdapter(
        mapping={"jurisdiction": "PA-ALLEGHENY", "state": "PA"},
        base_url="https://data.example",
        query="weights measures",
        title_pattern="(?i)weights.*measures",
    )
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert adapter.discover(client) == ["https://data.example/inspections.csv"]


def test_socrata_discover_builds_the_csv_endpoint():
    adapter = SocrataAdapter(
        mapping={"jurisdiction": "NY", "state": "NY"}, domain="data.example.gov", dataset="abcd-1234"
    )
    assert adapter.discover(None) == ["https://data.example.gov/resource/abcd-1234.csv?$limit=500000"]
