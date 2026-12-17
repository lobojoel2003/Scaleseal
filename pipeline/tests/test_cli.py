import json

from scaleseal_pipeline.canonical import COLUMNS
from scaleseal_pipeline.cli import main


def test_template(capsys):
    assert main(["template"]) == 0
    assert capsys.readouterr().out.strip() == ",".join(COLUMNS)


def test_sources_json(capsys):
    assert main(["sources", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert {a["key"] for a in data["adapters"]} >= {"canonical-csv", "tabular", "ckan", "nc-ncda-price-scanning"}


def test_convert_then_validate(tmp_path, capsys, fixtures):
    source = fixtures / "messy_records_request.csv"
    mapping = tmp_path / "map.yaml"
    mapping.write_text("jurisdiction: AZ\nstate: AZ\n")
    out = tmp_path / "canonical.csv"
    assert main(["convert", str(source), "--mapping", str(mapping), "--out", str(out)]) == 0
    assert main(["validate", str(out)]) == 0
    assert "4 valid records, 0 rows with problems" in capsys.readouterr().out
    assert main(["import", str(out), "--dry-run"]) == 0


def test_validate_reports_bad_files(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("a,b\n1,2\n")
    assert main(["validate", str(bad)]) == 2
    assert "missing columns" in capsys.readouterr().err


def test_missing_database_url_is_a_clear_error(monkeypatch, capsys):
    monkeypatch.delenv("SCALESEAL_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert main(["migrate"]) == 2
    assert "SCALESEAL_DATABASE_URL" in capsys.readouterr().err
