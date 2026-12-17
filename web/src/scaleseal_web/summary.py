"""Plain-words summaries of a store's record.

Every sentence is a :class:`Claim` that carries the ids of the records it
rests on, so the page can link each claim to its source records. Sentences
state only what the records say: a store "failed" a check only when the
record's result is ``fail``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from .formatting import fmt_date, fmt_money, fmt_pct, overcharge_rate, plural

RECENT_WINDOW = 4
_NUMBER_WORDS = {2: "both", 3: "all 3", 4: "all 4"}


@dataclass
class Claim:
    text: str
    refs: list[int] = field(default_factory=list)
    tone: str = "neutral"  # bad | good | neutral

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "refs": self.refs, "tone": self.tone}


def _when(record: dict[str, Any]) -> str:
    text = fmt_date(record["inspection_date"], record.get("date_precision", "day"))
    return ("in " if record.get("date_precision") == "month" else "on ") + text


def _price_detail(record: dict[str, Any], *, verb: bool = True) -> str | None:
    rate = overcharge_rate(record)
    if rate is None:
        return None
    items, over = record["items_checked"], record["overcharges"]
    noun = "item" if items == 1 else "items"
    linking = ("was " if over == 1 else "were ") if verb else ""
    return f"{over} of {items} {noun} ({fmt_pct(rate)}) {linking}overcharged"


def _price_claims(checks: list[dict[str, Any]]) -> list[Claim]:
    claims: list[Claim] = []
    if not checks:
        return claims
    recent = checks[:RECENT_WINDOW]
    fails = [c for c in recent if c["result"] == "fail"]
    refs = [c["id"] for c in recent]
    n = len(recent)
    if n == 1:
        verb = "Failed" if fails else "Passed"
        only = "its only price check on record" if len(checks) == 1 else "its last price check"
        claims.append(Claim(f"{verb} {only}.", refs, "bad" if fails else "good"))
    elif not fails:
        claims.append(Claim(f"Passed {_NUMBER_WORDS.get(n, f'all {n}')} of its last {n} price checks.", refs, "good"))
    elif len(fails) == n:
        claims.append(Claim(f"Failed {_NUMBER_WORDS.get(n, f'all {n}')} of its last {n} price checks.", refs, "bad"))
    else:
        claims.append(Claim(f"Failed {len(fails)} of the last {n} price checks.", refs, "bad"))

    latest = checks[0]
    detail = _price_detail(latest)
    outcome = "failed" if latest["result"] == "fail" else "passed"
    sentence = f"The most recent price check, {_when(latest)}, {outcome}"
    sentence += f": {detail}." if detail else "."
    claims.append(Claim(sentence, [latest["id"]], "bad" if latest["result"] == "fail" else "good"))

    measured = [c for c in checks if overcharge_rate(c) is not None]
    if measured:
        worst = max(measured, key=lambda c: (overcharge_rate(c) or 0, c["inspection_date"]))
        worst_rate = overcharge_rate(worst) or 0
        if worst["id"] != latest["id"] and worst_rate > 0:
            claims.append(
                Claim(
                    f"Its worst check on record, {_when(worst)}, found {_price_detail(worst, verb=False)}.",
                    [worst["id"]],
                    "bad",
                )
            )
    if len(checks) > RECENT_WINDOW:
        total_fails = sum(1 for c in checks if c["result"] == "fail")
        claims.append(
            Claim(
                f"Across all {len(checks)} price checks on record, it failed {total_fails}.",
                [c["id"] for c in checks],
                "bad" if total_fails else "good",
            )
        )
    return claims


def _device_claim(tests: list[dict[str, Any]], noun: str, plural_noun: str, label: str) -> Claim | None:
    if not tests:
        return None
    latest = tests[0]
    tested, rejected = latest.get("devices_tested"), latest.get("devices_rejected")
    when = _when(latest)
    if tested is not None and rejected is not None:
        if rejected == 0:
            what = f"all {tested} {plural_noun} passed" if tested != 1 else f"the one {noun} passed"
            return Claim(f"At its last {label} {when}, {what}.", [latest["id"]], "good")
        return Claim(
            f"At its last {label} {when}, {rejected} of {tested} {plural_noun} {'was' if rejected == 1 else 'were'} rejected.",
            [latest["id"]],
            "bad",
        )
    outcome = {"pass": "passed", "fail": "failed"}.get(latest["result"])
    if outcome is None:
        return None
    return Claim(f"Its last {label} {when} {outcome}.", [latest["id"]], "bad" if outcome == "failed" else "good")


def summarize(records: list[dict[str, Any]]) -> list[Claim]:
    """Build the plain-words summary from records ordered newest first."""
    inspections = [r for r in records if r["record_type"] == "inspection"]
    graded = [r for r in inspections if r["result"] in ("pass", "fail")]
    claims = _price_claims([r for r in graded if r["inspection_type"] == "price_verification"])

    penalties = [r for r in records if r["record_type"] == "penalty"]
    if penalties:
        total = sum((Decimal(p["penalty_amount"] or 0) for p in penalties), Decimal(0))
        first = min(p["inspection_date"] for p in penalties)
        claims.append(
            Claim(
                f"Paid {plural(len(penalties), 'fine')} totaling {fmt_money(total)} since {first.year}.",
                [p["id"] for p in penalties],
                "bad",
            )
        )
    pump = _device_claim(
        [r for r in graded if r["inspection_type"] == "fuel_dispenser"], "pump", "pumps", "fuel-pump test"
    )
    scale = _device_claim([r for r in graded if r["inspection_type"] == "scale"], "scale", "scales", "scale test")
    claims.extend(c for c in (pump, scale) if c)
    if not claims and records:
        latest = records[0]
        claims.append(
            Claim(f"{plural(len(records), 'record')} on file; the latest is from {_when(latest)[3:]}.", [latest["id"]])
        )
    return claims


def headline(store: dict[str, Any], claims: list[Claim]) -> str:
    """One sentence for page titles and link previews."""
    if claims:
        first = claims[0].text
        return f"{store['name']} {first[0].lower()}{first[1:]}"
    return f"{store['name']}: no inspection records yet."
