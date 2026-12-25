"""Finding, scoring and importing shops that could become Chmaba merchants.

The search uses Google's Places API. Google allows an app to keep a place ID but
not the shop's name, phone or address, so a found lead stores the ID and nothing
else from Google. ``google_details`` reads the rest live when a person opens the
lead, and its result must never be saved, logged or sent to the AI provider.
Details a person types in themselves are theirs and are stored normally.

Scoring is plain arithmetic, not a model opinion, and every point is explained
in ``score_reasons``.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PlatformSetting, SalesLead
from app.services.contacts import normalize_email
from app.verticals import COMPANY_VERTICALS

LEAD_STATUSES = ("new", "contacted", "replied", "demo", "won", "lost", "do_not_contact")
MAX_IMPORT_ROWS = 2000

GOOGLE_KEY_SETTING = "google_places_api_key"
GOOGLE_BASE = "https://places.googleapis.com/v1"
GOOGLE_NAME_PREFIX = "Google Maps: "

# south, west, north, east. Districts keep one city-wide search from returning
# the same 60 famous places every time.
AREAS: dict[str, dict[str, Any]] = {
    "phnom_penh": {
        "label": "Phnom Penh",
        "bbox": (11.42, 104.72, 11.73, 105.05),
        "districts": (
            "Toul Kork", "Chamkarmon", "Boeng Keng Kang", "Daun Penh", "7 Makara", "Sen Sok", "Mean Chey",
            "Chbar Ampov", "Pou Senchey", "Russey Keo", "Dangkao", "Chroy Changvar", "Prek Pnov", "Kamboul",
        ),
    },
    "siem_reap": {"label": "Siem Reap", "bbox": (13.30, 103.78, 13.42, 103.93), "districts": ("Siem Reap",)},
    "battambang": {"label": "Battambang", "bbox": (13.04, 103.14, 13.15, 103.26), "districts": ("Battambang",)},
    "sihanoukville": {"label": "Sihanoukville", "bbox": (10.55, 103.47, 10.70, 103.62), "districts": ("Sihanoukville",)},
}

# (what to search for, how the lead is labelled)
_GOOGLE_TERMS: dict[str, tuple[tuple[str, ...], str]] = {
    "electronics": (("phone shop", "computer shop"), "Phone or electronics shop"),
    "coffee": (("cafe",), "Café"),
    "restaurant": (("restaurant",), "Restaurant"),
    "mart": (("mini mart",), "Mart"),
    "shop": (("clothing store", "cosmetics shop"), "Retail shop"),
}

# Provincial landline codes. A landline can be called but not messaged.
_LANDLINE_PREFIXES = {
    "23", "24", "25", "26", "32", "33", "34", "35", "36", "42", "43", "44",
    "52", "53", "54", "55", "62", "63", "64", "65", "72", "73", "74", "75",
}


class LeadSearchError(RuntimeError):
    """Google Maps could not be searched."""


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


def score_lead(lead: SalesLead) -> None:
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
    if lead.telegram_chat_id:
        points.append((25, "Wrote to your Telegram bot"))
    if lead.email_clicked_at:
        points.append((15, "Clicked a link in your email"))
    if lead.facebook:
        points.append((10, "Facebook page"))
    if lead.email:
        points.append((5, "Email address"))
    if lead.address:
        points.append((5, "Address known, so you can visit"))
    if google_place_id(lead):
        points.append((10, "On Google Maps, where you can see its contact details"))
    lead.score = max(0, min(100, sum(value for value, _ in points)))
    lead.score_reasons = [f"{value:+d} {label}" for value, label in points]


def best_channel(lead: SalesLead) -> str:
    if lead.telegram_chat_id and lead.bot_state != "stopped":
        return "telegram_bot"
    if lead.telegram or is_mobile(lead.phone):
        return "telegram"
    if lead.facebook:
        return "facebook"
    if lead.email:
        return "email"
    if lead.phone:
        return "phone"
    return "google_maps" if google_place_id(lead) else "visit"


def known_name(lead: SalesLead) -> str | None:
    """The shop's name, or ``None`` while the lead is only a Google place ID."""
    return None if lead.name.startswith(GOOGLE_NAME_PREFIX) else lead.name


def google_place_id(lead: SalesLead) -> str | None:
    ref = lead.source_ref or ""
    return ref.removeprefix("google:") if ref.startswith("google:") else None


async def google_key(db: AsyncSession) -> str | None:
    row = await db.get(PlatformSetting, GOOGLE_KEY_SETTING)
    return ((row.value if row else None) or "").strip() or None


async def save_google_key(db: AsyncSession, value: str) -> None:
    """Store or, with an empty value, remove the key. The caller commits."""
    row = await db.get(PlatformSetting, GOOGLE_KEY_SETTING)
    cleaned = value.strip()
    if not cleaned:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(PlatformSetting(key=GOOGLE_KEY_SETTING, value=cleaned))
    else:
        row.value = cleaned


async def _google(method: str, path: str, key: str, fields: str, body: dict | None = None) -> dict[str, Any]:
    """One Places API call. Errors carry Google's reason but never the key."""
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.request(
                method, f"{GOOGLE_BASE}/{path}", json=body, headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": fields}
            )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise LeadSearchError(f"Google Maps did not answer ({type(exc).__name__}). Try again later.") from exc
    if response.status_code != 200:
        error = payload.get("error") if isinstance(payload, dict) else None
        reason = str((error or {}).get("message") or f"HTTP {response.status_code}")[:300].replace(key, "[key]")
        raise LeadSearchError(f"Google Maps refused the request: {reason}")
    return payload


async def search_google_ids(key: str, *, query: str, area: str) -> list[str]:
    """Place IDs for one search, up to Google's maximum of 60.

    Only IDs are requested. That is all we may keep, and Google does not charge
    for an IDs-only search.
    """
    south, west, north, east = AREAS[area]["bbox"]
    body: dict[str, Any] = {
        "textQuery": query,
        "pageSize": 20,
        "regionCode": "KH",
        "locationRestriction": {
            "rectangle": {"low": {"latitude": south, "longitude": west}, "high": {"latitude": north, "longitude": east}}
        },
    }
    ids: list[str] = []
    for _ in range(3):
        payload = await _google("POST", "places:searchText", key, "places.id,nextPageToken", body)
        ids += [place["id"] for place in payload.get("places") or [] if place.get("id")]
        if not payload.get("nextPageToken"):
            break
        body["pageToken"] = payload["nextPageToken"]
    return ids


async def google_details(key: str, place_id: str) -> dict[str, Any]:
    """A shop's public details, read live for the person looking at it now."""
    payload = await _google(
        "GET",
        f"places/{quote(place_id, safe='')}",
        key,
        "displayName,formattedAddress,internationalPhoneNumber,websiteUri,googleMapsUri,businessStatus",
    )
    phone = normalize_phone(payload.get("internationalPhoneNumber"))
    website = _http_url(payload.get("websiteUri"))
    return {
        "name": (payload.get("displayName") or {}).get("text"),
        "address": payload.get("formattedAddress"),
        "phone": phone or payload.get("internationalPhoneNumber"),
        "mobile": is_mobile(phone),
        "website": website,
        "facebook": normalize_facebook(website),
        "maps_url": _http_url(payload.get("googleMapsUri")),
        "closed": payload.get("businessStatus") in {"CLOSED_PERMANENTLY", "CLOSED_TEMPORARILY"},
    }


async def find_google_leads(db: AsyncSession, key: str, *, areas: list[str], verticals: list[str], limit: int) -> list[SalesLead]:
    """Up to ``limit`` unsaved leads for places not on the list yet.

    Business types take turns, and each run starts at a different district, so
    the list spreads over the city instead of filling up from one street.
    """
    known = set((await db.execute(select(SalesLead.source_ref).where(SalesLead.source_ref.is_not(None)))).scalars())
    searches: list[tuple[str, str, str, str]] = []
    places = [(area, district) for area in areas for district in AREAS[area]["districts"]]
    start = len(known) % len(places) if places else 0
    for area, district in places[start:] + places[:start]:
        for vertical in verticals:
            searches += [(area, district, vertical, term) for term in _GOOGLE_TERMS.get(vertical, ((), ""))[0]]
    share = max(1, -(-limit // max(1, len(verticals))))
    counts: dict[str, int] = {}
    leads: list[SalesLead] = []
    for area, district, vertical, term in searches:
        if len(leads) >= limit:
            break
        if counts.get(vertical, 0) >= share:
            continue
        label = AREAS[area]["label"]
        where = label if district == label else f"{district}, {label}"
        # A few from each search, so one district cannot use up the whole share.
        taken = 0
        for place_id in await search_google_ids(key, query=f"{term} in {where}, Cambodia", area=area):
            ref = f"google:{place_id}"
            if ref in known or len(ref) > 300:
                continue
            if len(leads) >= limit or counts.get(vertical, 0) >= share or taken >= 5:
                break
            known.add(ref)
            lead = SalesLead(
                name=f"{GOOGLE_NAME_PREFIX}{_GOOGLE_TERMS[vertical][1]}, {district}",
                vertical=vertical, area=label, source="google", source_ref=ref, status="new", contact_count=0,
            )
            score_lead(lead)
            leads.append(lead)
            counts[vertical] = counts.get(vertical, 0) + 1
            taken += 1
    return leads


def _clip(value: str | None, size: int) -> str | None:
    cleaned = " ".join((value or "").split())
    return cleaned[:size] or None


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
