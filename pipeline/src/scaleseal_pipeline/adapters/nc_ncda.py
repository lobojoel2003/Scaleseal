"""North Carolina: NCDA&CS quarterly price-scanning penalty releases.

The N.C. Department of Agriculture and Consumer Services' Standards Division
publishes a press release every quarter naming the stores that paid fines
for price-scanning errors. Each store paragraph names the store, its address,
the fine, and the inspections behind it: how many items were checked, how many
rang up high, and in which month. A store fails when its overcharge rate is
above 2%.

The releases are prose, so this adapter reads them sentence by sentence and
keeps each sentence as the record's ``notes`` so a reader can check the
numbers against the words they came from. Each record links back to the
release with a text fragment (``#:~:text=``) that scrolls to the store.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any
from urllib.parse import quote, urljoin, urlparse

from bs4 import BeautifulSoup, Tag

from ..models import DatePrecision, InspectionType, Record, RecordType, Result, StoreRef
from ..normalize import clean_space, slugify, split_store_name
from ..parsing import MONTHS, month_number, parse_date, parse_decimal
from .base import Adapter, ParseReport, SourceDocument, register

INDEX_URL = "https://www.ncagr.gov/news/press-releases"
SEED_URLS = [
    "https://www.ncagr.gov/news/press-releases/2026/10/19/19-stores-pay-fines-price-scanning-errors",
]
THRESHOLD = 0.02  # NCDA&CS fails a store whose overcharge rate is above 2%

_MONTH_NAMES = "|".join(sorted((m for m in MONTHS), key=len, reverse=True))
_MONTH_RE = re.compile(rf"\b({_MONTH_NAMES})\.?(?:\s+(\d{{4}}))?\b", re.I)
_PAID_RE = re.compile(
    r"\b(?:paid|pays|was fined|were fined|was assessed|agreed to pay)\s+(?:a\s+)?(?:fines?\s+of\s+|penalt(?:y|ies)\s+of\s+|total\s+of\s+)?\$\s?([\d,]+(?:\.\d{2})?)",
    re.I,
)
_COUNTY_PREFIX_RE = re.compile(r"^\s*In\s+([A-Z][A-Za-z.' -]+?)\s+County\s*,\s*", re.S)
_COUNTY_HEADING_RE = re.compile(r"^([A-Z][A-Za-z.' -]+?)\s+County:?$")
_HEAD_PATTERNS = [
    re.compile(
        r"^(?P<name>.+?),?\s+(?:located\s+)?at\s+(?P<address>\d[^,]*?),?\s+in\s+(?P<city>[A-Z][\w.' -]+?)\s*,?$"
    ),
    re.compile(r"^(?P<name>.+?),\s+(?P<address>\d[^,]*?)\s+in\s+(?P<city>[A-Z][\w.' -]+?)\s*,?$"),
    re.compile(r"^(?P<name>.+?),\s+(?P<address>\d[^,]*?),\s+(?P<city>[A-Z][\w.' -]+?)\s*,?$"),
    re.compile(r"^(?P<name>.+?)\s+in\s+(?P<city>[A-Z][\w.' -]+?)\s*,?$"),
]
_WORD_NUMBERS = {
    "no": 0, "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
    "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}  # fmt: skip
_NUM = r"(\d[\d,]*|" + "|".join(_WORD_NUMBERS) + r")"
_OVER_RE = re.compile(_NUM + r"\s+(?:items?\s+)?(?:were\s+)?over-?charge[sd]?\b", re.I)
_UNDER_RE = re.compile(_NUM + r"\s+(?:items?\s+)?(?:were\s+)?under-?charge[sd]?\b", re.I)
_ITEMS_RES = [
    re.compile(r"(\d[\d,]*)[- ]item\b", re.I),
    re.compile(
        r"(?:out of|of|from|among|in|on)\s+(?:a\s+)?(?:lot\s+of\s+|sample\s+of\s+|total\s+of\s+)?(\d[\d,]*)\s+items\b",
        re.I,
    ),
    re.compile(r"(\d[\d,]*)\s+items\s+(?:were\s+)?(?:scanned|checked|tested|inspected|sampled)", re.I),
    re.compile(r"lot\s+of\s+(\d[\d,]*)\b", re.I),
]
_RATE_RE = re.compile(r"(?:error|overcharge)\s+rate\s+(?:of\s+)?(\d+(?:\.\d+)?)\s*(?:percent|%)", re.I)
_SENTENCE_SPLIT = re.compile(r"(?<=[a-z0-9%)\]])[.!?]\s+(?=[A-Z])")
_ABBREVIATIONS = re.compile(
    r"\b(St|Ave|Rd|Dr|Blvd|Hwy|Pkwy|Ln|Ct|Mt|Ft|No|Inc|Co|Corp|Jr|Sr|N|S|E|W|U\.S|Jan|Feb|Mar|Apr|Aug|Sept?|Oct|Nov|Dec)\.\s",
    re.I,
)


def _to_int(token: str) -> int:
    token = token.lower().replace(",", "")
    return _WORD_NUMBERS[token] if token in _WORD_NUMBERS else int(token)


def _sentences(text: str) -> list[str]:
    protected = _ABBREVIATIONS.sub(lambda m: m.group(0).replace(". ", "\u2024 "), text)
    parts = _SENTENCE_SPLIT.split(protected)
    return [p.replace("\u2024", ".").strip() for p in parts if p.strip()]


def release_date(soup: BeautifulSoup, url: str | None) -> date | None:
    for attrs in (
        {"property": "article:published_time"},
        {"name": "date"},
        {"name": "dcterms.date"},
        {"itemprop": "datePublished"},
    ):
        meta = soup.find("meta", attrs=dict(attrs))
        if isinstance(meta, Tag) and meta.get("content"):
            parsed = parse_date(str(meta["content"])[:10])
            if parsed:
                return parsed
    time_tag = soup.find("time")
    if isinstance(time_tag, Tag):
        parsed = parse_date(str(time_tag.get("datetime") or "")[:10]) or parse_date(time_tag.get_text(" ", strip=True))
        if parsed:
            return parsed
    if url:
        match = re.search(r"/(20\d\d)/(\d{1,2})/(\d{1,2})/", urlparse(url).path)
        if match:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    text = soup.get_text(" ", strip=True)[:3000]
    match = re.search(rf"\b({_MONTH_NAMES})\.?\s+(\d{{1,2}}),\s+(20\d\d)\b", text, re.I)
    if match:
        month = month_number(match.group(1))
        if month:
            return date(int(match.group(3)), month, int(match.group(2)))
    return None


def _content_root(soup: BeautifulSoup) -> Tag:
    for selector in ("article", "main", "[role=main]", ".field--name-body", ".content"):
        found = soup.select_one(selector)
        if found is not None and len(found.find_all("p")) >= 2:
            return found
    body = soup.body
    return body if body is not None else soup


def _blocks(root: Tag) -> list[str]:
    blocks: list[str] = []
    for element in root.find_all(["h2", "h3", "h4", "h5", "p", "li"]):
        if element.name in {"p", "li"} and element.find_parent(["li"]) is not None and element.name == "p":
            continue
        text = clean_space(element.get_text(" ", strip=True))
        if text:
            blocks.append(text.replace(" ,", ",").replace(" .", "."))
    return blocks


def _infer_year(month: int, stated_year: int | None, published: date) -> int:
    if stated_year:
        return stated_year
    return published.year if month <= published.month else published.year - 1


def parse_store_head(head: str) -> dict[str, str | None]:
    head = re.sub(r"^\s*(?:The|And|Also,?)\s+", "", head.strip()).rstrip(" ,")
    for pattern in _HEAD_PATTERNS:
        match = pattern.match(head)
        if match:
            parts = match.groupdict()
            return {
                "name": clean_space(parts.get("name")),
                "address": clean_space(parts.get("address")),
                "city": clean_space(parts.get("city")),
            }
    return {"name": clean_space(head.split(",")[0]), "address": None, "city": None}


def parse_inspection_sentence(sentence: str, published: date) -> dict[str, Any] | None:
    """Extract one inspection from a sentence, or ``None`` if it has none."""
    lowered = sentence.lower()
    if not re.search(r"inspect|lot\b|items?\b|error rate", lowered):
        return None
    if _PAID_RE.search(sentence) and not re.search(r"overcharge|error rate|items", lowered):
        return None
    month_match = _MONTH_RE.search(sentence)
    if not month_match:
        return None
    month = month_number(month_match.group(1))
    if month is None:
        return None
    year = _infer_year(month, int(month_match.group(2)) if month_match.group(2) else None, published)
    over_match = _OVER_RE.search(sentence)
    under_match = _UNDER_RE.search(sentence)
    items: int | None = None
    for pattern in _ITEMS_RES:
        items_match = pattern.search(sentence)
        if items_match:
            items = _to_int(items_match.group(1))
            break
    rate_match = _RATE_RE.search(sentence)
    rate = float(rate_match.group(1)) / 100 if rate_match else None
    overcharges = _to_int(over_match.group(1)) if over_match else None
    undercharges = _to_int(under_match.group(1)) if under_match else None

    if re.search(r"\b(?:initial|first)\b", lowered):
        stage = "initial"
    elif re.search(r"follow-?\s?up|second|third|re-?inspection|subsequent|later", lowered):
        stage = "follow_up"
    else:
        stage = None

    if re.search(r"\bpass(?:ed|es)?\b", lowered) and not re.search(r"\bfail", lowered):
        result = Result.PASS
    elif re.search(r"\bfail(?:ed|s)?\b|\bexcessive\b", lowered):
        result = Result.FAIL
    elif items and overcharges is not None:
        result = Result.FAIL if overcharges / items > THRESHOLD else Result.PASS
    elif rate is not None:
        result = Result.FAIL if rate > THRESHOLD else Result.PASS
    else:
        result = Result.UNKNOWN

    if result is Result.UNKNOWN and items is None and overcharges is None and rate is None:
        return None
    return {
        "date": date(year, month, 1),
        "items": items,
        "overcharges": overcharges,
        "undercharges": undercharges,
        "rate": rate,
        "stage": stage,
        "result": result,
    }


@register
class NcPriceScanningAdapter(Adapter):
    key = "nc-ncda-price-scanning"
    title = "North Carolina NCDA&CS price-scanning penalty releases"
    jurisdiction = "NC"
    homepage = INDEX_URL

    def discover(self, client: Any) -> list[str]:
        urls = list(self.options.get("seed_urls") or SEED_URLS)
        try:
            response = client.get(self.options.get("index_url", INDEX_URL))
            response.raise_for_status()
        except Exception:
            return urls
        soup = BeautifulSoup(response.text, "html.parser")
        for link in soup.find_all("a", href=True):
            href = str(link["href"])
            label = link.get_text(" ", strip=True).lower()
            if "scann" in href.lower() or ("scann" in label and "fine" in label) or "price-scanning" in href:
                absolute = urljoin(str(response.url), href)
                if absolute not in urls:
                    urls.append(absolute)
        return urls

    def parse(self, document: SourceDocument) -> ParseReport:
        report = ParseReport()
        soup = BeautifulSoup(document.text(), "html.parser")
        published = release_date(soup, document.url)
        if published is None:
            report.warnings.append("could not find the release date")
            return report
        page_url = document.url or ""
        release_slug = slugify(urlparse(page_url).path.rsplit("/", 1)[-1] or published.isoformat())
        county: str | None = None
        for block in _blocks(_content_root(soup)):
            heading = _COUNTY_HEADING_RE.match(block)
            if heading and len(block) < 60:
                county = heading.group(1)
                continue
            paid = _PAID_RE.search(block)
            if not paid:
                continue
            block_county = county
            prefix = _COUNTY_PREFIX_RE.match(block)
            body = block
            if prefix:
                block_county = prefix.group(1).strip()
                body = block[prefix.end() :]
            paid_in_body = _PAID_RE.search(body)
            if paid_in_body is None:
                continue
            head = parse_store_head(body[: paid_in_body.start()])
            if not head["name"] or len(head["name"] or "") > 120:
                report.warnings.append(f"could not read the store in: {block[:120]}")
                continue
            amount = parse_decimal(paid_in_body.group(1))
            name = str(head["name"])
            chain, number = split_store_name(name)
            store = StoreRef(
                name=name,
                state="NC",
                address=head["address"],
                city=head["city"],
                county=block_county,
                chain=chain,
                store_number=number,
            )
            store_slug = slugify(f"{name} {head['address'] or head['city'] or ''}")
            fragment = "#:~:text=" + quote(name[:60], safe="")
            link = page_url + fragment if page_url else None
            base_id = f"{release_slug}:{store_slug}"
            if amount is not None:
                report.records.append(
                    Record(
                        record_type=RecordType.PENALTY,
                        source_record_id=f"{base_id}:penalty",
                        jurisdiction="NC",
                        store=store,
                        inspection_date=published,
                        inspection_type=InspectionType.PRICE_VERIFICATION,
                        result=Result.FAIL,
                        penalty_amount=amount,
                        notes=block,
                        source_url=link,
                        raw={"release_date": published.isoformat(), "block": block},
                    )
                )
            for index, sentence in enumerate(_sentences(body), start=1):
                found = parse_inspection_sentence(sentence, published)
                if not found:
                    continue
                record = Record(
                    record_type=RecordType.INSPECTION,
                    source_record_id=f"{base_id}:inspection-{index}",
                    jurisdiction="NC",
                    store=store,
                    inspection_date=found["date"],
                    date_precision=DatePrecision.MONTH,
                    inspection_type=InspectionType.PRICE_VERIFICATION,
                    inspection_stage=found["stage"],
                    result=found["result"],
                    items_checked=found["items"],
                    overcharges=found["overcharges"],
                    undercharges=found["undercharges"],
                    notes=sentence,
                    source_url=link,
                    raw={"release_date": published.isoformat(), "sentence": sentence, "stated_rate": found["rate"]},
                )
                problems = record.validate()
                if problems:
                    report.warnings.append(f"{name}: " + "; ".join(problems))
                else:
                    report.records.append(record)
        if not report.records:
            report.warnings.append("no store entries found; the release format may have changed")
        return report
