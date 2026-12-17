"""A fictional demo dataset.

The stores, brands and results below are invented. They exist so that a fresh
install shows a working map and timelines, and so that the canonical format
has a complete worked example. Cities and ZIP codes are real so the map looks
right; the store names and street addresses are not. Every demo record is
loaded with source kind ``demo`` and the web app shows a banner while any
demo data is present.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .models import DatePrecision, InspectionType, Record, RecordType, Result, StoreRef

DEMO_URL = "https://github.com/lobojoel2003/Scaleseal/blob/main/docs/demo-data.md"
END = date(2026, 11, 30)

CITIES: dict[str, list[tuple[str, str, float, float, str]]] = {
    "NC": [
        ("Raleigh", "Wake", 35.7796, -78.6382, "27601"), ("Durham", "Durham", 35.9940, -78.8986, "27701"),
        ("Greensboro", "Guilford", 36.0726, -79.7920, "27401"), ("Charlotte", "Mecklenburg", 35.2271, -80.8431, "28202"),
        ("Fayetteville", "Cumberland", 35.0527, -78.8784, "28301"), ("Wilmington", "New Hanover", 34.2257, -77.9447, "28401"),
        ("Asheville", "Buncombe", 35.5951, -82.5515, "28801"), ("Rocky Mount", "Nash", 35.9382, -77.7905, "27804"),
        ("Goldsboro", "Wayne", 35.3849, -77.9928, "27530"), ("Lumberton", "Robeson", 34.6182, -79.0086, "28358"),
    ],
    "PA-ALLEGHENY": [
        ("Pittsburgh", "Allegheny", 40.4406, -79.9959, "15222"), ("McKeesport", "Allegheny", 40.3478, -79.8645, "15132"),
        ("Bethel Park", "Allegheny", 40.3276, -80.0395, "15102"), ("Monroeville", "Allegheny", 40.4212, -79.7881, "15146"),
        ("Coraopolis", "Allegheny", 40.5184, -80.1667, "15108"),
    ],
    "AZ": [
        ("Phoenix", "Maricopa", 33.4484, -112.0740, "85004"), ("Tucson", "Pima", 32.2226, -110.9747, "85701"),
        ("Mesa", "Maricopa", 33.4152, -111.8315, "85201"), ("Flagstaff", "Coconino", 35.1983, -111.6513, "86001"),
        ("Yuma", "Yuma", 32.6927, -114.6277, "85364"),
    ],
    "WI": [
        ("Milwaukee", "Milwaukee", 43.0389, -87.9065, "53202"), ("Madison", "Dane", 43.0731, -89.4012, "53703"),
        ("Green Bay", "Brown", 44.5133, -88.0133, "54301"), ("Eau Claire", "Eau Claire", 44.8113, -91.4985, "54701"),
        ("La Crosse", "La Crosse", 43.8014, -91.2396, "54601"),
    ],
}  # fmt: skip
STORE_COUNTS = {"NC": 24, "PA-ALLEGHENY": 12, "AZ": 12, "WI": 12}

# (brand, kind, base error tendency) - all fictional
BRANDS: list[tuple[str, str, float]] = [
    ("Penny Wise Dollar", "dollar", 0.030), ("Thrift Lane", "dollar", 0.022),
    ("Bluebird Grocery", "grocery", 0.012), ("Harvest Basket Market", "grocery", 0.010),
    ("Maple Street Foods", "grocery", 0.014), ("Corner Pantry", "convenience", 0.018),
    ("Summit Gas & Go", "fuel", 0.016), ("Ridgeline Fuel", "fuel", 0.012),
    ("Prairie Hardware", "hardware", 0.010), ("Lakeside Pharmacy", "pharmacy", 0.008),
]  # fmt: skip
STREETS = [
    "Market St", "Commerce Blvd", "Oak Ridge Rd", "Union Ave", "Station Dr", "Mill Pond Rd", "Harbor Way",
    "Cedar Ln", "Main St", "Elm St", "Lakeview Pkwy", "Granite Ave", "Willow Creek Rd", "Foundry St",
]  # fmt: skip


@dataclass
class _Store:
    jurisdiction: str
    ref: StoreRef
    kind: str
    tendency: float
    key: str


def _binomial(rng: random.Random, n: int, p: float) -> int:
    return sum(1 for _ in range(n) if rng.random() < p)


def _stores(rng: random.Random) -> list[_Store]:
    stores: list[_Store] = []
    for jurisdiction, count in STORE_COUNTS.items():
        cities = CITIES[jurisdiction]
        state = jurisdiction[:2]
        for index in range(count):
            city, county, lat, lon, zip_code = cities[index % len(cities)]
            brand, kind, tendency = BRANDS[rng.randrange(len(BRANDS))]
            if index == 0 and jurisdiction == "NC":
                brand, kind, tendency = BRANDS[0]
            number = str(rng.randrange(100, 9900))
            ref = StoreRef(
                name=f"{brand} #{number}",
                state=state,
                address=f"{rng.randrange(100, 9800)} {STREETS[rng.randrange(len(STREETS))]}",
                city=city,
                zip=zip_code,
                county=county,
                store_number=number,
                chain=brand,
                latitude=round(lat + rng.uniform(-0.045, 0.045), 5),
                longitude=round(lon + rng.uniform(-0.055, 0.055), 5),
            )
            spread = rng.choice([0.4, 0.6, 0.8, 1.0, 1.2, 1.6, 2.2])
            stores.append(_Store(jurisdiction, ref, kind, tendency * spread, f"{jurisdiction.lower()}-{index:03d}"))
    return stores


def _month(d: date) -> date:
    return d.replace(day=1)


def _showcase(store: _Store) -> list[Record]:
    """A scripted history for the first NC store, used in docs and screenshots."""
    events = [
        (date(2024, 4, 1), "initial", 0, 1),
        (date(2025, 5, 1), "initial", 4, 0),
        (date(2025, 7, 1), "follow_up", 3, 1),
        (date(2026, 1, 1), "reinspection", 1, 0),
        (date(2026, 8, 1), "initial", 5, 1),
        (date(2026, 10, 1), "follow_up", 3, 0),
    ]
    records: list[Record] = []
    for n, (when, stage, over, under) in enumerate(events, start=1):
        records.append(_price(store, n, when, 50, over, under, stage, DatePrecision.MONTH))
    records.append(
        _penalty(
            store,
            90,
            date(2025, 10, 20),
            Decimal("1155.00"),
            "Paid after failing an initial and a follow-up price check in 2025.",
        )
    )
    records.append(
        _penalty(
            store,
            91,
            date(2026, 11, 16),
            Decimal("2310.00"),
            "Paid after failing an initial and a follow-up price check in 2026.",
        )
    )
    return records


def _price(
    store: _Store, n: int, when: date, items: int, over: int, under: int, stage: str | None, precision: DatePrecision
) -> Record:
    rate = over / items
    return Record(
        record_type=RecordType.INSPECTION,
        source_record_id=f"demo-{store.key}-{n:03d}",
        jurisdiction=store.jurisdiction,
        store=store.ref,
        inspection_date=_month(when) if precision is DatePrecision.MONTH else when,
        date_precision=precision,
        inspection_type=InspectionType.PRICE_VERIFICATION,
        inspection_stage=stage,
        result=Result.FAIL if rate > 0.02 else Result.PASS,
        items_checked=items,
        overcharges=over,
        undercharges=under,
        notes=f"Fictional demo record: {over} of {items} items rang up higher than the posted price.",
        source_url=f"{DEMO_URL}#{store.key}",
    )


def _penalty(store: _Store, n: int, when: date, amount: Decimal, note: str) -> Record:
    return Record(
        record_type=RecordType.PENALTY,
        source_record_id=f"demo-{store.key}-{n:03d}",
        jurisdiction=store.jurisdiction,
        store=store.ref,
        inspection_date=when,
        inspection_type=InspectionType.PRICE_VERIFICATION,
        result=Result.FAIL,
        penalty_amount=amount,
        notes="Fictional demo record. " + note,
        source_url=f"{DEMO_URL}#{store.key}",
    )


def _devices(store: _Store, n: int, when: date, kind: InspectionType, tested: int, rejected: int) -> Record:
    noun = "fuel dispensers" if kind is InspectionType.FUEL_DISPENSER else "scales"
    return Record(
        record_type=RecordType.INSPECTION,
        source_record_id=f"demo-{store.key}-{n:03d}",
        jurisdiction=store.jurisdiction,
        store=store.ref,
        inspection_date=when,
        inspection_type=kind,
        result=Result.FAIL if rejected else Result.PASS,
        devices_tested=tested,
        devices_rejected=rejected,
        seal_status="rejected" if rejected else "sealed",
        notes=f"Fictional demo record: {rejected} of {tested} {noun} rejected.",
        source_url=f"{DEMO_URL}#{store.key}",
    )


def generate(seed: int = 2026) -> list[Record]:
    rng = random.Random(seed)
    records: list[Record] = []
    for store in _stores(rng):
        if store.key == "nc-000":
            records.extend(_showcase(store))
            continue
        nc = store.jurisdiction == "NC"
        items = 50 if nc else 100
        precision = DatePrecision.MONTH if nc else DatePrecision.DAY
        n = 0
        when = date(2022, 1, 10) + timedelta(days=rng.randrange(0, 330))
        while when <= END:
            n += 1
            over = _binomial(rng, items, store.tendency)
            under = _binomial(rng, items, store.tendency / 2)
            record = _price(store, n, when, items, over, under, "initial", precision)
            records.append(record)
            if record.result is Result.FAIL:
                follow = when + timedelta(days=rng.randrange(35, 80))
                if follow <= END:
                    n += 1
                    over2 = _binomial(rng, items, store.tendency * 0.75)
                    under2 = _binomial(rng, items, store.tendency / 3)
                    second = _price(store, n, follow, items, over2, under2, "follow_up", precision)
                    records.append(second)
                    if second.result is Result.FAIL:
                        paid = follow + timedelta(days=rng.randrange(60, 110))
                        if paid <= END:
                            n += 1
                            amount = Decimal(rng.randrange(4, 60) * 85).quantize(Decimal("0.01"))
                            records.append(
                                _penalty(
                                    store, n, paid, amount, "Paid after failing an initial and a follow-up price check."
                                )
                            )
                    when = follow
            when += timedelta(days=rng.randrange(170, 330))
        year_start = date(2022, 3, 1) + timedelta(days=rng.randrange(0, 200))
        for year_offset in range(5):
            check = year_start + timedelta(days=365 * year_offset + rng.randrange(-30, 30))
            if check > END:
                break
            if store.kind in {"fuel", "convenience"} or (store.kind == "grocery" and rng.random() < 0.35):
                n += 1
                tested = rng.choice([6, 8, 8, 10, 12, 16])
                records.append(
                    _devices(
                        store,
                        n,
                        check,
                        InspectionType.FUEL_DISPENSER,
                        tested,
                        _binomial(rng, tested, 0.03 + store.tendency),
                    )
                )
            if store.kind in {"grocery", "hardware", "pharmacy", "convenience"}:
                n += 1
                tested = rng.choice([1, 2, 3, 4, 6])
                when_scale = check + timedelta(days=rng.randrange(0, 20))
                if when_scale <= END:
                    records.append(
                        _devices(store, n, when_scale, InspectionType.SCALE, tested, _binomial(rng, tested, 0.04))
                    )
    records.sort(key=lambda r: (r.jurisdiction, r.source_record_id))
    return records
