"""Normalization helpers: states, ZIP codes, street addresses, store names.

Matching the same store across sources is the hardest part of this project:
one agency writes ``123 North Main Street, Suite B`` and another writes
``123 N MAIN ST``. :func:`store_match_key` reduces both to the same key.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata

from .models import StoreRef

STATE_NAMES: dict[str, str] = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico",
}  # fmt: skip
_STATE_BY_NAME = {name.upper(): code for code, name in STATE_NAMES.items()}
_STATE_BY_NAME.update({"N.C.": "NC", "N. CAROLINA": "NC", "WASHINGTON DC": "DC", "D.C.": "DC"})

# USPS Publication 28 street suffixes and secondary words most often seen in
# inspection records. Keys are the long forms; values the standard abbreviations.
_SUFFIXES = {
    "ALLEY": "ALY", "AVENUE": "AVE", "AV": "AVE", "BOULEVARD": "BLVD", "BYPASS": "BYP",
    "CIRCLE": "CIR", "COURT": "CT", "CROSSING": "XING", "DRIVE": "DR", "DR.": "DR",
    "EXPRESSWAY": "EXPY", "EXTENSION": "EXT", "FREEWAY": "FWY", "HIGHWAY": "HWY",
    "HWY.": "HWY", "LANE": "LN", "PARKWAY": "PKWY", "PIKE": "PIKE", "PLACE": "PL",
    "PLAZA": "PLZ", "POINT": "PT", "ROAD": "RD", "ROUTE": "RTE", "SQUARE": "SQ",
    "STREET": "ST", "STR": "ST", "TERRACE": "TER", "TRAIL": "TRL", "TURNPIKE": "TPKE",
    "WAY": "WAY", "CENTER": "CTR", "CENTRE": "CTR", "SHOPPING CENTER": "CTR",
}  # fmt: skip
_DIRECTIONALS = {
    "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W",
    "NORTHEAST": "NE", "NORTHWEST": "NW", "SOUTHEAST": "SE", "SOUTHWEST": "SW",
}  # fmt: skip
_UNIT_WORDS = r"(?:SUITE|STE|UNIT|APT|BLDG|BUILDING|SPACE|SPC|RM|ROOM|LOT|#)"
_UNIT_RE = re.compile(rf"\s+{_UNIT_WORDS}\.?\s*[A-Z0-9-]+\b.*$")
_HWY_RE = re.compile(
    r"\b(?:(?:US|U S|STATE|NC|SR)\s+)?(?:HIGHWAY|HWY|ROUTE|RTE)\s+(\d+[A-Z]?)\b"
    r"|\b(?:US|U S|NC|SR|STATE ROUTE|STATE HIGHWAY)\s+(\d+[A-Z]?)\b"
)

# Chains whose names appear in many formats ("DOLLAR GENERAL STORE #1234",
# "Dollar General 1234", "DG #1234"). Keys are normalized prefixes.
KNOWN_CHAINS: dict[str, str] = {
    "DOLLAR GENERAL": "Dollar General", "DG MARKET": "Dollar General", "FAMILY DOLLAR": "Family Dollar",
    "DOLLAR TREE": "Dollar Tree", "WALMART": "Walmart", "WAL MART": "Walmart",
    "WALMART SUPERCENTER": "Walmart", "SAMS CLUB": "Sam's Club", "TARGET": "Target",
    "KROGER": "Kroger", "FOOD LION": "Food Lion", "HARRIS TEETER": "Harris Teeter",
    "LOWES FOODS": "Lowes Foods", "LOWES HOME": "Lowe's", "LOWES": "Lowe's",
    "HOME DEPOT": "The Home Depot", "THE HOME DEPOT": "The Home Depot", "CVS": "CVS",
    "WALGREENS": "Walgreens", "RITE AID": "Rite Aid", "PUBLIX": "Publix", "ALDI": "Aldi",
    "SAFEWAY": "Safeway", "ALBERTSONS": "Albertsons", "GIANT EAGLE": "Giant Eagle",
    "GIANT": "Giant", "WEGMANS": "Wegmans", "SHEETZ": "Sheetz", "WAWA": "Wawa",
    "SPEEDWAY": "Speedway", "CIRCLE K": "Circle K", "7 ELEVEN": "7-Eleven", "SEVEN ELEVEN": "7-Eleven",
    "QUIKTRIP": "QuikTrip", "KWIK TRIP": "Kwik Trip", "CASEYS": "Casey's", "BIG LOTS": "Big Lots",
    "OLLIES": "Ollie's Bargain Outlet", "PETSMART": "PetSmart", "PETCO": "Petco",
    "TRACTOR SUPPLY": "Tractor Supply", "BJS": "BJ's Wholesale Club", "COSTCO": "Costco",
    "FRED MEYER": "Fred Meyer", "MEIJER": "Meijer", "HEB": "H-E-B", "H E B": "H-E-B",
    "INGLES": "Ingles", "BILO": "Bi-Lo", "PIGGLY WIGGLY": "Piggly Wiggly", "SPROUTS": "Sprouts",
    "TRADER JOES": "Trader Joe's", "WHOLE FOODS": "Whole Foods Market", "STAPLES": "Staples",
    "OFFICE DEPOT": "Office Depot", "BEST BUY": "Best Buy", "MACYS": "Macy's", "KOHLS": "Kohl's",
    "ROSS": "Ross", "TJ MAXX": "TJ Maxx", "MARSHALLS": "Marshalls", "FIVE BELOW": "Five Below",
    "AUTOZONE": "AutoZone", "ADVANCE AUTO PARTS": "Advance Auto Parts", "OREILLY AUTO": "O'Reilly Auto Parts",
    "DICKS SPORTING GOODS": "Dick's Sporting Goods", "ACADEMY SPORTS": "Academy Sports + Outdoors",
}  # fmt: skip
_CHAIN_PREFIXES = sorted(KNOWN_CHAINS, key=len, reverse=True)
_STORE_NUMBER_RE = re.compile(
    r"(?:#|\bNO\.?\s*|\bSTORE\s*(?:#|NO\.?)?\s*|\bUNIT\s*)\s*(\d{1,6}[A-Z]?)\b|\b(\d{3,6})\s*$"
)


def strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


def clean_space(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()
    return cleaned or None


def normalize_state(value: str | None) -> str | None:
    """Return a two-letter state code for a code or a full state name."""
    value = clean_space(value)
    if not value:
        return None
    upper = value.upper().strip(".")
    if len(upper) == 2 and upper in STATE_NAMES:
        return upper
    if upper.replace(".", "") in STATE_NAMES:
        return upper.replace(".", "")
    return _STATE_BY_NAME.get(upper) or _STATE_BY_NAME.get(value.upper())


def normalize_zip(value: str | int | None) -> str | None:
    """Return a five-digit ZIP code, restoring leading zeros lost by spreadsheets."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    if re.fullmatch(r"\d+\.0", text):  # 2701.0 from a numeric spreadsheet cell
        text = text[:-2]
    match = re.match(r"^(\d{3,5})(?:[-\s]?\d{4})?$", text)
    if not match:
        return None
    return match.group(1).zfill(5)


def _token_key(text: str) -> str:
    text = strip_accents(text).upper()
    text = text.replace("'", "").replace("\u2019", "").replace("&", " AND ")
    text = re.sub(r"[^\w\s#-]", " ", text)
    text = re.sub(r"(?<=\w)-(?=\w)", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_street(address: str | None) -> str | None:
    """Reduce a street address to a comparable key: ``123 N MAIN ST``."""
    if not address:
        return None
    text = _token_key(address)
    text = _UNIT_RE.sub("", text)
    text = _HWY_RE.sub(lambda m: f"HWY {m.group(1) or m.group(2)}", text)
    words = text.split()
    out: list[str] = []
    for i, word in enumerate(words):
        if word in _DIRECTIONALS and (i == 1 or i == len(words) - 1 or (i > 0 and words[i - 1].isdigit())):
            out.append(_DIRECTIONALS[word])
        elif (word in _SUFFIXES and i == len(words) - 1) or (
            word in _SUFFIXES and i > 0 and i + 1 < len(words) and words[i + 1] in _DIRECTIONALS
        ):
            out.append(_SUFFIXES[word])
        else:
            out.append(word)
    key = " ".join(out).replace("#", "").strip()
    return key or None


def normalize_name(name: str) -> str:
    return _token_key(name)


def split_store_name(name: str) -> tuple[str | None, str | None]:
    """Return ``(chain, store_number)`` parsed from a store name.

    >>> split_store_name("DOLLAR GENERAL STORE #12345")
    ('Dollar General', '12345')
    """
    key = normalize_name(name)
    chain: str | None = None
    for prefix in _CHAIN_PREFIXES:
        if key == prefix or key.startswith(prefix + " "):
            chain = KNOWN_CHAINS[prefix]
            break
    number: str | None = None
    match = _STORE_NUMBER_RE.search(strip_accents(name).upper())
    if match:
        number = (match.group(1) or match.group(2)).lstrip("0") or "0"
    return chain, number


def display_name(name: str) -> str:
    """Tidy a store name for display without losing information."""
    name = clean_space(name) or name
    if name.isupper() or name.islower():
        name = smart_title(name)
    return name


def smart_title(text: str) -> str:
    small = {"of", "and", "the", "at", "on", "in", "for"}
    keep_upper = {
        "CVS",
        "BJS",
        "BJ'S",
        "DG",
        "US",
        "NC",
        "SR",
        "HWY",
        "II",
        "III",
        "IV",
        "LLC",
        "INC",
        "NE",
        "NW",
        "SE",
        "SW",
        "N",
        "S",
        "E",
        "W",
        "IGA",
        "ABC",
        "QT",
    }
    words = text.split()
    out = []
    for i, word in enumerate(words):
        upper = word.upper()
        if upper in keep_upper:
            out.append(upper)
        elif (i > 0 and word.lower() in small) or re.match(r"^\d+(ST|ND|RD|TH)$", upper):
            out.append(word.lower())
        else:
            out.append("-".join(part[:1].upper() + part[1:].lower() for part in word.split("-")))
    return " ".join(out)


def store_match_key(store: StoreRef) -> str:
    """Return the key used to decide that two records describe the same store.

    Address-based keys win: chains renumber and rename stores, but the
    building stays put. Without a street address we fall back to the city,
    the normalized name and the store number.
    """
    state = store.state.upper()
    street = normalize_street(store.address)
    zip5 = normalize_zip(store.zip)
    if street and re.match(r"^\d", street):
        locality = zip5 or normalize_name(store.city or "")
        return f"{state}|{locality}|{street}"
    city = normalize_name(store.city or "")
    chain, number = split_store_name(store.name)
    name_key = normalize_name(chain or store.name)
    return f"{state}|{city}|{name_key}|{number or ''}"


def store_id_for(match_key: str) -> str:
    """Stable, URL-safe, 12-character store id derived from the match key."""
    return hashlib.sha1(match_key.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def slugify(text: str) -> str:
    text = strip_accents(text).lower()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-")[:80] or "store"
