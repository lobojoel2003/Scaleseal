from datetime import date
from decimal import Decimal

from scaleseal_web.summary import headline, summarize


def check(i, when, result, items=50, over=0, precision="month"):
    return {
        "id": i,
        "record_type": "inspection",
        "inspection_type": "price_verification",
        "result": result,
        "inspection_date": when,
        "date_precision": precision,
        "items_checked": items,
        "overcharges": over,
    }


def test_failed_three_of_last_four_with_refs():
    records = [
        check(6, date(2026, 10, 1), "fail", over=3),
        check(5, date(2026, 8, 1), "fail", over=5),
        check(4, date(2026, 1, 1), "pass", over=1),
        check(3, date(2025, 7, 1), "fail", over=3),
        check(2, date(2025, 5, 1), "fail", over=4),
    ]
    claims = summarize(records)
    assert claims[0].text == "Failed 3 of the last 4 price checks."
    assert claims[0].refs == [6, 5, 4, 3]
    assert claims[0].tone == "bad"
    assert (
        claims[1].text == "The most recent price check, in October 2026, failed: 3 of 50 items (6%) were overcharged."
    )
    assert claims[2].text == "Its worst check on record, in August 2026, found 5 of 50 items (10%) overcharged."
    assert claims[3].text == "Across all 5 price checks on record, it failed 4."
    assert headline({"name": "Corner Pantry #4"}, claims) == "Corner Pantry #4 failed 3 of the last 4 price checks."


def test_all_passed_and_single_checks():
    passed = summarize([check(2, date(2026, 5, 3), "pass", precision="day"), check(1, date(2025, 5, 3), "pass")])
    assert passed[0].text == "Passed both of its last 2 price checks."
    assert "on May 3, 2026, passed: 0 of 50 items (0%) were overcharged" in passed[1].text
    single = summarize([check(1, date(2026, 5, 1), "fail", over=2)])
    assert single[0].text == "Failed its only price check on record."


def test_fines_pumps_and_scales():
    records = [
        {
            "id": 9,
            "record_type": "penalty",
            "inspection_type": "price_verification",
            "result": "fail",
            "inspection_date": date(2026, 7, 21),
            "date_precision": "day",
            "penalty_amount": Decimal("1665.00"),
        },
        {
            "id": 8,
            "record_type": "inspection",
            "inspection_type": "fuel_dispenser",
            "result": "fail",
            "inspection_date": date(2026, 6, 2),
            "date_precision": "day",
            "devices_tested": 12,
            "devices_rejected": 1,
        },
        {
            "id": 7,
            "record_type": "inspection",
            "inspection_type": "scale",
            "result": "pass",
            "inspection_date": date(2026, 6, 2),
            "date_precision": "day",
            "devices_tested": 3,
            "devices_rejected": 0,
        },
        {
            "id": 6,
            "record_type": "penalty",
            "inspection_type": "price_verification",
            "result": "fail",
            "inspection_date": date(2024, 2, 1),
            "date_precision": "day",
            "penalty_amount": Decimal("500"),
        },
    ]
    texts = [c.text for c in summarize(records)]
    assert texts == [
        "Paid 2 fines totaling $2,165 since 2024.",
        "At its last fuel-pump test on Jun 2, 2026, 1 of 12 pumps was rejected.",
        "At its last scale test on Jun 2, 2026, all 3 scales passed.",
    ]


def test_records_without_results_still_get_a_sentence():
    records = [
        {
            "id": 1,
            "record_type": "inspection",
            "inspection_type": "other",
            "result": "unknown",
            "inspection_date": date(2026, 1, 5),
            "date_precision": "day",
        }
    ]
    assert summarize(records)[0].text == "1 record on file; the latest is from Jan 5, 2026."
    assert summarize([]) == []
