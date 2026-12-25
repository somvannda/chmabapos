"""Finding, scoring and importing shops that could become Chmaba merchants.

The search reads OpenStreetMap, which publishes shops' own public business
details under the ODbL (credit "© OpenStreetMap contributors"). The default
query server allows commercial use; the main overpass-api.de server does not, so
do not point ``LEAD_SEARCH_URL`` at it. One small query per city, one at a time.

Scoring is plain arithmetic, not a model opinion, and every point is explained
in ``score_reasons``.
"""
from __future__ import annotations

import csv
import io
import re
from decimal import Decimal
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Company, SalesLead
from app.services.contacts import normalize_email
from app.verticals import COMPANY_VERTICALS

LEAD_STATUSES = ("new", "contacted", "replied", "demo", "won", "lost", "do_not_contact")
MAX_IMPORT_ROWS = 2000

# south, west, north, east
AREAS: dict[str, dict[str, Any]] = {
    "phnom_penh": {"label": "Phnom Penh", "bbox": (11.42, 104.72, 11.73, 105.05)},
    "siem_reap": {"label": "Siem Reap", "bbox": (13.30, 103.78, 13.42, 103.93)},
    "battambang": {"label": "Battambang", "bbox": (13.04, 103.14, 13.15, 103.26)},
    "sihanoukville": {"label": "Sihanoukville", "bbox": (10.55, 103.47, 10.70, 103.62)},
}

_OSM_TAGS: dict[str, tuple[tuple[str, str], ...]] = {
    "electronics": (("shop", "mobile_phone|electronics|computer"),),
    "coffee": (("amenity", "cafe"), ("shop", "coffee")),
    "restaurant": (("amenity", "restaurant|fast_food"),),
    "mart": (("shop", "convenience|supermarket|greengrocer"),),
    "shop": (("shop", "clothes|shoes|cosmetics|gift|hardware|stationery|books|toys|furniture|jewelry|bicycle|beauty|variety_store"),),
}

# Provincial landline codes. A landline can be called but not messaged.
_LANDLINE_PREFIXES = {
    "23", "24", "25", "26", "32", "33", "34", "35", "36", "42", "43", "44",
    "52", "53", "54", "55", "62", "63", "64", "65", "72", "73", "74", "75",
}


class LeadSearchError(RuntimeError):
    """The public map service could not be searched."""


class LeadImportError(ValueError):
    """The pasted list cannot be read."""


class LeadConflict(ValueError):
    """The shop is already on the list."""


def normalize_phone(value: str | None) -> str | None:
    """A Cambodian number as ``+855…``, or ``None`` when it is not one."""
    for part in re.split(r"[;,/|]", value or ""):
        digits = re.sub(r"\D", "", part)
        if digits.startswith("00855"):
            digits = digits[5:]
        elif digits.startswith("855"):
            digits = digits[3:]
        digits = digits.lstrip("0")
        if 8 <= len(digits) <= 9:
            return f"+855{digits}"
    return None


def is_mobile(phone: str | None) -> bool:
    return bool(phone and phone.startswith("+855") and phone[4:6] not in _LANDLINE_PREFIXES)


def _http_url(value: str | None) -> str | None:
    """An http(s) URL or ``None``; map data is untrusted, so no other scheme."""
    raw = (value or "").strip().split(";")[0].strip()
    if not raw:
        return None
    if "://" not in raw:
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or "." not in parsed.netloc or len(raw) > 300:
        return None
    return raw


def normalize_facebook(value: str | None) -> str | None:
    raw = (value or "").strip().split(";")[0].strip()
    if not raw:
        return None
    if re.fullmatch(r"[A-Za-z0-9.\-]{3,80}", raw) and not re.search(r"\.(com|me)$", raw):
        return f"https://www.facebook.com/{raw}"
    url = _http_url(raw)
    host = urlparse(url).netloc.lower() if url else ""
    if host in {"fb.com", "fb.me", "m.me"} or host == "facebook.com" or host.endswith(".facebook.com"):
        return url
    return None


def normalize_telegram(value: str | None) -> str | None:
    """A bare public username from ``@name`` or a t.me link."""
    raw = (value or "").strip()
    match = re.search(r"(?:t\.me|telegram\.me)/([A-Za-z0-9_]{4,32})/?$", raw) or re.fullmatch(r"@?([A-Za-z][A-Za-z0-9_]{3,31})", raw)
    return match.group(1) if match else None


def score_lead(lead: SalesLead, *, chain: bool = False) -> None:
    """Set ``score`` (0-100) and the reasons a person can check."""
    points = [(30, "Matches a business type you serve" if lead.vertical != "general" else "Shop")]
    if lead.vertical == "electronics":
        points.append((15, "Phone and electronics is Chmaba's deepest feature set"))
    if is_mobile(lead.phone):
        points.append((25, "Mobile number to call or try on Telegram"))
    elif lead.phone:
        points.append((15, "Landline to call"))
    if lead.telegram:
        points.append((10, "Public Telegram"))
    if lead.facebook:
        points.append((10, "Facebook page"))
    if lead.email:
        points.append((5, "Email address"))
    if lead.address or lead.latitude is not None:
        points.append((5, "Location known, so you can visit"))
    if chain:
        points.append((-40, "Part of a chain that likely has a system already"))
    lead.score = max(0, min(100, sum(value for value, _ in points)))
    lead.score_reasons = [f"{value:+d} {label}" for value, label in points]


def best_channel(lead: SalesLead) -> str:
    if lead.telegram or is_mobile(lead.phone):
        return "telegram"
    if lead.facebook:
        return "facebook"
    if lead.email:
        return "email"
    if lead.phone:
        return "phone"
    return "visit"


def build_query(area: str, verticals: list[str]) -> str:
    bbox = ",".join(str(value) for value in AREAS[area]["bbox"])
    clauses = "".join(
        f'nwr["{key}"~"^({values})$"]["name"]({bbox});'
        for vertical in verticals
        for key, values in _OSM_TAGS.get(vertical, ())
    )
    return f"[out:json][timeout:60];({clauses});out center tags 5000;"


def _vertical_for(tags: dict[str, str]) -> str | None:
    for vertical, rules in _OSM_TAGS.items():
        for key, values in rules:
            if tags.get(key) in values.split("|"):
                return vertical
    return None


def _clip(value: str | None, size: int) -> str | None:
    cleaned = " ".join((value or "").split())
    return cleaned[:size] or None


def parse_elements(payload: dict[str, Any], *, area: str) -> list[SalesLead]:
    """Turn a map response into unsaved, scored leads. Pure, so it is testable."""
    leads: list[SalesLead] = []
    for element in payload.get("elements") or []:
        tags = element.get("tags") or {}
        vertical = _vertical_for(tags)
        # Khmer name first: it is what the owner calls the shop.
        name = _clip(tags.get("name") or tags.get("name:km") or tags.get("name:en"), 160)
        if not name or vertical is None or not element.get("id"):
            continue
        point = element.get("center") or element
        address = _clip(
            tags.get("addr:full")
            or " ".join(filter(None, [tags.get("addr:housenumber"), tags.get("addr:street"), tags.get("addr:suburb")])),
            300,
        )
        email = normalize_email((tags.get("contact:email") or tags.get("email") or "").split(";")[0])
        lead = SalesLead(
            name=name,
            vertical=vertical,
            area=AREAS[area]["label"],
            address=address,
            phone=normalize_phone(tags.get("contact:mobile") or tags.get("contact:phone") or tags.get("phone") or tags.get("mobile")),
            telegram=normalize_telegram(tags.get("contact:telegram")),
            facebook=normalize_facebook(tags.get("contact:facebook") or tags.get("facebook")),
            website=_http_url(tags.get("contact:website") or tags.get("website")),
            email=email,
            latitude=Decimal(str(point["lat"])).quantize(Decimal("0.000001")) if point.get("lat") is not None else None,
            longitude=Decimal(str(point["lon"])).quantize(Decimal("0.000001")) if point.get("lon") is not None else None,
            source="openstreetmap",
            source_ref=f"osm:{element.get('type', 'node')}/{element['id']}",
            status="new",
            contact_count=0,
        )
        if lead.website and lead.facebook is None:
            lead.facebook = normalize_facebook(lead.website)
        score_lead(lead, chain=bool(tags.get("brand") or tags.get("brand:wikidata")))
        leads.append(lead)
    return leads


async def search_area(area: str, verticals: list[str]) -> list[SalesLead]:
    contact = settings.mail_reply_to or "support@chmaba.com"
    try:
        async with httpx.AsyncClient(timeout=75) as client:
            response = await client.post(
                settings.lead_search_url,
                data={"data": build_query(area, verticals)},
                headers={"User-Agent": f"Chmaba-lead-finder/1.0 (https://chmaba.com; {contact})"},
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise LeadSearchError(f"The map search for {AREAS[area]['label']} failed ({type(exc).__name__}). Try again later or add shops by hand.") from exc
    return parse_elements(payload, area=area)


def _name_key(value: str | None) -> str:
    return re.sub(r"[\W_]+", "", (value or "").casefold())


async def drop_known(db: AsyncSession, leads: list[SalesLead]) -> list[SalesLead]:
    """Remove shops already on the list or already on Chmaba, best first.

    ``source_ref`` and phone are checked against every status, including
    ``do_not_contact``, so a shop that said no is never added again.
    """
    refs = set((await db.execute(select(SalesLead.source_ref).where(SalesLead.source_ref.is_not(None)))).scalars())
    phones = set((await db.execute(select(SalesLead.phone).where(SalesLead.phone.is_not(None)))).scalars())
    merchants = {_name_key(name) for name in (await db.execute(select(Company.name))).scalars()}
    merchants.discard("")
    fresh: list[SalesLead] = []
    for lead in sorted(leads, key=lambda item: (-item.score, item.name)):
        if lead.source_ref in refs or (lead.phone and lead.phone in phones) or _name_key(lead.name) in merchants:
            continue
        refs.add(lead.source_ref)
        if lead.phone:
            phones.add(lead.phone)
        fresh.append(lead)
    return fresh


def balance(leads: list[SalesLead], limit: int) -> list[SalesLead]:
    """Take turns between business types so cafés do not crowd out the rest."""
    queues: dict[str, list[SalesLead]] = {}
    for lead in leads:
        queues.setdefault(lead.vertical, []).append(lead)
    picked: list[SalesLead] = []
    while len(picked) < limit and any(queues.values()):
        for queue in queues.values():
            if queue and len(picked) < limit:
                picked.append(queue.pop(0))
    return picked


def clean_values(values: dict[str, Any]) -> dict[str, Any]:
    """Normalise the fields a person typed. Raises ``LeadConflict`` when unusable."""
    cleaned = dict(values)
    if "name" in cleaned:
        cleaned["name"] = _clip(cleaned["name"], 160)
        if not cleaned["name"]:
            raise LeadConflict("Give the shop a name")
    if "vertical" in cleaned and cleaned["vertical"] not in COMPANY_VERTICALS:
        cleaned["vertical"] = "general"
    for key, clean in (
        ("phone", normalize_phone),
        ("telegram", normalize_telegram),
        ("facebook", normalize_facebook),
        ("website", _http_url),
        ("email", normalize_email),
    ):
        if key in cleaned:
            raw = (cleaned[key] or "").strip()
            cleaned[key] = clean(raw)
            if raw and cleaned[key] is None:
                raise LeadConflict(f"That {key} does not look right: {raw[:80]}")
    for key, size in (("area", 80), ("address", 300)):
        if key in cleaned:
            cleaned[key] = _clip(cleaned[key], size)
    if "notes" in cleaned:
        cleaned["notes"] = (cleaned["notes"] or "").strip()[:4000] or None
    return cleaned


async def _duplicate(db: AsyncSession, values: dict[str, Any]) -> bool:
    checks = [
        getattr(SalesLead, key) == values[key]
        for key in ("phone", "telegram", "facebook", "email")
        if values.get(key)
    ]
    if not checks:
        checks = [func.lower(SalesLead.name) == values["name"].lower()]
    return await db.scalar(select(SalesLead.id).where(or_(*checks)).limit(1)) is not None


async def create_lead(db: AsyncSession, values: dict[str, Any], *, source: str = "manual") -> SalesLead:
    cleaned = clean_values(values)
    if await _duplicate(db, cleaned):
        raise LeadConflict(f"{cleaned['name']} is already on the list")
    lead = SalesLead(**cleaned, source=source, status="new", contact_count=0)
    score_lead(lead)
    db.add(lead)
    await db.flush()
    return lead


_HEADERS = {
    "name": ("name", "shop", "shop_name", "store", "business"),
    "vertical": ("vertical", "type", "business_type", "category"),
    "phone": ("phone", "mobile", "tel", "telephone"),
    "telegram": ("telegram", "tg"),
    "facebook": ("facebook", "fb", "page"),
    "website": ("website", "site", "url"),
    "email": ("email", "mail"),
    "area": ("area", "city", "province"),
    "address": ("address", "location"),
    "notes": ("notes", "note", "comment"),
}


async def import_leads(db: AsyncSession, raw: str) -> dict[str, Any]:
    """Add shops from pasted CSV or spreadsheet cells. Bad rows are reported."""
    text = raw.lstrip("\ufeff").strip()
    if not text:
        raise LeadImportError("Paste at least one shop")
    delimiter = "\t" if "\t" in text.splitlines()[0] else ","
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = {re.sub(r"[^a-z0-9]+", "_", (name or "").strip().lower()).strip("_"): name for name in reader.fieldnames or []}
    columns = {field: headers[alias] for field, aliases in _HEADERS.items() for alias in reversed(aliases) if alias in headers}
    if "name" not in columns:
        raise LeadImportError("The first row needs column names, including name. Example: name,type,phone,telegram,facebook,area")
    created = skipped = 0
    errors: list[str] = []
    for line, row in enumerate(reader, start=2):
        if line - 1 > MAX_IMPORT_ROWS:
            errors.append(f"Stopped after {MAX_IMPORT_ROWS} rows")
            break
        values = {field: (row.get(column) or "").strip() for field, column in columns.items()}
        if not any(values.values()):
            continue
        values["vertical"] = values.get("vertical", "").lower() or "general"
        try:
            await create_lead(db, values, source="import")
            created += 1
        except LeadConflict as exc:
            skipped += 1
            if len(errors) < 20:
                errors.append(f"Row {line}: {exc}")
    return {"created": created, "skipped": skipped, "errors": errors}
