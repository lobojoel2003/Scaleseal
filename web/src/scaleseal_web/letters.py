"""Complaint and public-records-request letters.

Letters are composed on the server and shown to the person, who sends them
from their own email or the agency's own form. Scaleseal never stores what
people type into these forms.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any
from urllib.parse import quote

from .formatting import TYPE_PLURALS, fmt_date

PROBLEMS = {
    "price": ("Price overcharge", "a price-scanning overcharge: the register charged more than the posted price"),
    "fuel": ("Fuel pump", "a fuel pump that may be charging for more fuel than it delivers"),
    "scale": ("Scale", "a scale that may be weighing incorrectly"),
    "package": ("Short package", "a package that may contain less than its label states"),
    "other": ("Weights and measures problem", "a weights-and-measures problem"),
}
FORM_HINTS = {
    "price": "the register charged more than the shelf tag or ad",
    "fuel": "the pump charged for more fuel than it seemed to deliver",
    "scale": "a weight or a price per pound looked wrong",
    "package": "less inside than the label says",
    "other": "anything else about weights, measures or prices",
}


@dataclass
class Letter:
    to_name: str
    to_email: str | None
    subject: str
    body: str

    @property
    def mailto(self) -> str | None:
        if not self.to_email:
            return None
        return f"mailto:{quote(self.to_email, safe='@')}?subject={quote(self.subject, safe='')}&body={quote(self.body, safe='')}"


def _clip(value: str | None, limit: int) -> str:
    return (value or "").strip()[:limit]


def _money(value: str | None) -> str | None:
    text = _clip(value, 20).lstrip("$").replace(",", "")
    if not text:
        return None
    try:
        return f"${float(text):,.2f}"
    except ValueError:
        return None


def store_address(store: dict[str, Any]) -> str:
    line = ", ".join(p for p in (store.get("address"), store.get("city")) if p)
    tail = " ".join(p for p in (store.get("state"), store.get("zip")) if p)
    return f"{line}, {tail}" if line else tail


def office_name(office: dict[str, Any]) -> str:
    return f"{office['agency']}, {office['division']}" if office.get("division") else office["agency"]


def complaint_letter(store: dict[str, Any], office: dict[str, Any], form: dict[str, Any], store_url: str) -> Letter:
    requested = str(form.get("problem") or "")
    kind = requested if requested in PROBLEMS else "price"
    title, description = PROBLEMS[kind]
    visit = form.get("visit_date")
    lines = [
        f"To the {office_name(office)}:",
        "",
        f"I am reporting {description}.",
        "",
        f"Store: {store['name']}",
        f"Address: {store_address(store)}",
    ]
    if isinstance(visit, date):
        lines.append(f"Date of visit: {fmt_date(visit)}")
    item = _clip(form.get("item"), 200)
    if item:
        lines.append(f"Item or pump/scale: {item}")
    shelf, charged = _money(form.get("shelf_price")), _money(form.get("charged_price"))
    if shelf:
        lines.append(f"Posted or advertised price: {shelf}")
    if charged:
        lines.append(f"Price charged: {charged}")
    receipt = form.get("receipt")
    if receipt in ("yes", "no"):
        lines.append("Receipt: I kept my receipt." if receipt == "yes" else "Receipt: I did not keep a receipt.")
    details = _clip(form.get("details"), 1500)
    if details:
        lines += ["", "What happened:", details]
    lines += [
        "",
        f"This store's public inspection history is at {store_url}",
        "",
        "Please let me know if you need anything else from me.",
    ]
    signer = [_clip(form.get("name"), 120), _clip(form.get("contact"), 200)]
    signer = [s for s in signer if s]
    if signer:
        lines += ["", *signer]
    subject = f"{title} at {store['name']}, {store.get('city') or store['state']}"
    return Letter(office_name(office), office.get("complaint_email"), subject, "\n".join(lines))


def records_request_letter(
    office: dict[str, Any],
    *,
    types: list[str],
    start: date,
    end: date,
    requester: dict[str, Any],
    template_url: str,
    site_url: str,
    fee_cap: int = 25,
) -> Letter:
    kinds = [TYPE_PLURALS.get(t, t) for t in types] or ["weights-and-measures inspections"]
    what = kinds[0] if len(kinds) == 1 else ", ".join(kinds[:-1]) + " and " + kinds[-1]
    law = office.get("records_law_name") or "state public records law"
    citation = f" ({office['records_law_citation']})" if office.get("records_law_citation") else ""
    holder = office.get("division") or office["agency"]
    lines = [
        f"To the public records officer, {office_name(office)}:",
        "",
        f"Under the {law}{citation}, I request copies of records held by the {holder} showing the results of all "
        f"{what} conducted between {fmt_date(start)} and {fmt_date(end)}.",
        "",
        "For each inspection, please include, where the records contain it:",
        "- the store or business name and any store number",
        "- the street address, city and ZIP code",
        "- the inspection date, and whether it was an initial or a follow-up inspection",
    ]
    if "price_verification" in types or not types:
        lines.append("- for price checks: the number of items checked, overcharges and undercharges, and the result")
    if {"fuel_dispenser", "scale"} & set(types) or not types:
        lines.append("- for fuel pump and scale tests: the number of devices tested and rejected, and the result")
    lines += [
        "- any penalty, fine or stop-sale order that followed, with its amount and date",
        "",
        "I ask that the records be provided electronically in a machine-readable format such as CSV or Excel, if "
        "they are kept that way. An existing database export is welcome as it is. For reference, a column "
        f"template is available at {template_url}",
        "",
        "If any part of this request is denied, please cite the exemption that applies and release the rest. "
        f"If fees will exceed ${fee_cap}, please let me know before fulfilling the request. I ask that fees be "
        "waived: the records will be published free of charge as open data so shoppers can see inspection "
        f"results ({site_url}), and they are not sought for commercial use.",
        "",
        "Thank you for your help.",
    ]
    signer = [_clip(requester.get(k), 200) for k in ("name", "organization", "email", "address")]
    signer = [s for s in signer if s]
    if signer:
        lines += ["", *signer]
    subject = f"Public records request: {what}, {fmt_date(start)} to {fmt_date(end)}"
    return Letter(office_name(office), office.get("records_email"), subject, "\n".join(lines))
