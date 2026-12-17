from datetime import date
from decimal import Decimal
from urllib.parse import unquote

from scaleseal_web.config import Settings
from scaleseal_web.formatting import compact, fmt_date, fmt_money, fmt_pct
from scaleseal_web.letters import complaint_letter, records_request_letter

STORE = {"name": "Bluebird Market #101", "address": "123 S Main St", "city": "Graham", "state": "NC", "zip": "27253"}
OFFICE = {
    "code": "NC",
    "agency": "N.C. Department of Agriculture and Consumer Services",
    "division": "Standards Division",
    "complaint_email": "complaints@example.gov",
    "records_law_name": "North Carolina Public Records Act",
    "records_law_citation": "N.C.G.S. ch. 132",
    "records_email": None,
}


def test_formatting():
    assert fmt_date(date(2026, 3, 1), "month") == "March 2026"
    assert fmt_date(date(2026, 3, 7)) == "Mar 7, 2026"
    assert fmt_money(Decimal("1665.00")) == "$1,665"
    assert fmt_money(Decimal("12.5")) == "$12.50"
    assert fmt_pct(0.06) == "6%"
    assert fmt_pct(0.025) == "2.5%"
    assert compact(64410) == "64.4K"
    assert compact(480) == "480"


def test_complaint_letter_and_mailto():
    letter = complaint_letter(
        STORE,
        OFFICE,
        {
            "problem": "price",
            "visit_date": date(2026, 12, 1),
            "item": "Coffee",
            "shelf_price": "3.5",
            "charged_price": "$4.25",
            "receipt": "yes",
            "details": "Rang up high & fast",
            "name": "Pat",
        },
        store_url="https://scaleseal.example/stores/abc",
    )
    assert letter.subject == "Price overcharge at Bluebird Market #101, Graham"
    assert "Posted or advertised price: $3.50" in letter.body
    assert "Price charged: $4.25" in letter.body
    assert "Date of visit: Dec 1, 2026" in letter.body
    assert (
        letter.body.splitlines()[0]
        == "To the N.C. Department of Agriculture and Consumer Services, Standards Division:"
    )
    assert letter.mailto is not None and letter.mailto.startswith("mailto:complaints@example.gov?subject=")
    assert "&" not in letter.mailto.split("body=")[1]
    assert unquote(letter.mailto.split("body=")[1]) == letter.body


def test_complaint_letter_ignores_bad_input():
    letter = complaint_letter(
        STORE, {**OFFICE, "complaint_email": None}, {"problem": "nonsense", "shelf_price": "abc"}, "u"
    )
    assert letter.subject.startswith("Price overcharge")
    assert "Posted or advertised price" not in letter.body
    assert letter.mailto is None


def test_records_request_letter_cites_the_law():
    letter = records_request_letter(
        OFFICE,
        types=["price_verification", "fuel_dispenser"],
        start=date(2026, 7, 1),
        end=date(2026, 12, 17),
        requester={"name": "Pat Q", "email": "pat@example.org"},
        template_url="https://s.example/t.csv",
        site_url="https://s.example/",
    )
    assert "Under the North Carolina Public Records Act (N.C.G.S. ch. 132)" in letter.body
    assert "price checks and fuel pump tests conducted between Jul 1, 2026 and Dec 17, 2026" in letter.body
    assert letter.body.rstrip().endswith("pat@example.org")
    assert letter.mailto is None


def test_tile_origin_for_csp():
    assert Settings(database_url="x").tile_origin == "https://tile.openstreetmap.org"
    assert (
        Settings(database_url="x", tile_url="https://{s}.tiles.example.com/{z}/{x}/{y}.png").tile_origin
        == "https://*.tiles.example.com"
    )
    assert Settings(database_url="x", tile_url="").tile_origin is None
