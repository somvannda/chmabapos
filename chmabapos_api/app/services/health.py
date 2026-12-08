"""Platform self-monitoring: probe every dependency, page when one breaks.

The product's own ``/health`` endpoint only answers for the database, so a
broken payment provider, a dead storefront or a mailbox that refuses mail all
looked identical to a quiet afternoon. This module sweeps the dependencies that
actually have to work for a merchant to sell - database, KHQR checkout, outbound
mail, media storage and the customer-facing hosts - records the result, and
pages the internal operations chat when one of them stays down.

Two design choices matter:

* A sweep rewrites one row per check (``system_health_checks``) and appends an
  event only when the state *changes*. The admin page and the alerting rule ask
  "is this healthy now, and since when", which a heartbeat table answers badly.
* KHQR is judged from both sides. Probing ChmabaPay only proves the provider is
  up; the failures that hurt are the ones the API itself saw while a cashier was
  trying to take money, so ``record_khqr_failure`` feeds those into the same
  check.
"""
from __future__ import annotations

import asyncio
import logging
import os
import tempfile
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Awaitable, Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Company, Store, SystemHealthCheck, SystemHealthEvent, utcnow
from app.services.ai import load_ai_settings, resolve_provider as resolve_ai_provider
from app.services.mail import load_mail_settings, resolve_provider
from app.services.payments.base import PaymentProviderError
from app.services.payments.chamabapay import ChmabaPayClient
from app.services.platform_config import load_payment_settings, save_payment_settings
from app.telegram import alerts_enabled, send_telegram_message

logger = logging.getLogger(__name__)

STATUS_OK = "ok"
STATUS_DEGRADED = "degraded"
STATUS_DOWN = "down"
STATUS_SKIPPED = "skipped"
STATUS_UNKNOWN = "unknown"

UNHEALTHY_STATUSES = frozenset({STATUS_DEGRADED, STATUS_DOWN})
STATUS_ORDER = {STATUS_DOWN: 0, STATUS_DEGRADED: 1, STATUS_UNKNOWN: 2, STATUS_OK: 3, STATUS_SKIPPED: 4}
SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}

RESEND_DOMAINS_ENDPOINT = "https://api.resend.com/domains"
TELEGRAM_API_BASE = "https://api.telegram.org"
# A getMe call is tiny; if it has not answered in a few seconds the network, not
# the bot, is the problem. Two short attempts fit inside the sweep's own ceiling
# and stop one stalled DNS lookup or TLS handshake from painting the board red.
TELEGRAM_PROBE_ATTEMPTS = 2
# The admin page filters its transition table by state and by check, so it asks
# for more history than the handful of rows an alert formatter needs.
ADMIN_EVENT_WINDOW = 200


def _probe_timeout(*, read: float | None = None) -> httpx.Timeout:
    """A per-probe timeout that leaves room for the probe to report its own error.

    ``_run_probe`` caps every probe at ``HEALTH_CHECK_TIMEOUT_SECONDS``. When a
    probe's own timeout is the same value, the outer cap usually wins the race
    and the board only ever reads "Timed out after 12s" - the operator loses
    whether DNS, TCP or the response stalled, and every transient blip looks
    identical. Finishing a couple of seconds earlier lets the probe name what
    actually failed.
    """
    ceiling = max(4.0, float(settings.health_check_timeout_seconds))
    connect = max(3.0, min(5.0, ceiling / 3))
    return httpx.Timeout(connect=connect, read=read if read is not None else ceiling - 2, write=connect, pool=connect)


# Recent KHQR attempts, kept in memory. The point is to notice a burst within
# the current process ("cashiers are failing right now"), not to keep an audit
# trail - the provider error is already logged and the order never commits.
_KHQR_FAILURE_WINDOW: deque[tuple[datetime, str]] = deque(maxlen=100)
_KHQR_SUCCESSES: deque[datetime] = deque(maxlen=200)


@dataclass(frozen=True)
class CheckResult:
    """What one probe concluded."""

    status: str
    summary: str
    detail: str | None = None
    latency_ms: int | None = None


@dataclass(frozen=True)
class Check:
    """A named probe and the rules that decide how loudly it may shout.

    ``severity`` controls paging only: a ``critical`` check that degrades pages,
    a ``warning`` one has to be fully down, and ``info`` never pages. Every state
    is still visible on the admin page.

    ``impact`` and ``remedy`` are what the alert says instead of the probe's own
    vocabulary. Whoever reads it at 3am is holding a phone, not the repository:
    "merchants cannot take QR payments" is the news, "khqr_generation is down" is
    not, and "check the mail provider key" is the action.
    """

    name: str
    label: str
    category: str
    severity: str
    probe: Callable[[AsyncSession], Awaitable[CheckResult]]
    impact: str = ""
    remedy: str = ""


def record_khqr_success() -> None:
    """Note that a KHQR code was minted, clearing a failure streak."""
    _KHQR_SUCCESSES.append(utcnow())


def record_khqr_failure(reason: str) -> None:
    """Note that ChmabaPay refused or could not serve a KHQR request.

    Called from the checkout path right before the 502 goes back to the cashier.
    Cheap on purpose: it must never be the reason a sale fails differently.
    """
    _KHQR_FAILURE_WINDOW.append((utcnow(), (reason or "ChmabaPay request failed")[:400]))


def reset_khqr_signals() -> None:
    """Clear the in-memory signal (tests only)."""
    _KHQR_FAILURE_WINDOW.clear()
    _KHQR_SUCCESSES.clear()


def _recent_khqr_failures() -> list[str]:
    """Failures inside the window, unless a later success proved the provider works.

    Ordering matters: a mint that succeeded after the last failure means ChmabaPay
    is serving requests again, so an earlier burst must not keep the platform red
    for the rest of the window.
    """
    cutoff = utcnow() - timedelta(minutes=max(1, settings.health_check_khqr_failure_window_minutes))
    while _KHQR_FAILURE_WINDOW and _KHQR_FAILURE_WINDOW[0][0] < cutoff:
        _KHQR_FAILURE_WINDOW.popleft()
    latest_success = _KHQR_SUCCESSES[-1] if _KHQR_SUCCESSES else None
    return [
        reason
        for failed_at, reason in _KHQR_FAILURE_WINDOW
        if latest_success is None or failed_at > latest_success
    ]


def _link_entries(obj: Company | Store) -> dict[str, dict]:
    """Every ABA PayWay link on a store or company, keyed by currency.

    Mirrors ``_aba_links_for`` in the checkout module: the JSON map is the source
    of truth and the legacy USD columns still answer when a record predates it.
    Kept in step deliberately - a check that read the map differently from the
    checkout path could report green while a sale is refused.
    """
    links = {
        str(currency).upper(): dict(entry)
        for currency, entry in (getattr(obj, "aba_payway_links", None) or {}).items()
        if isinstance(entry, dict)
    }
    legacy = getattr(obj, "aba_payway_link", None)
    if legacy and "USD" not in links:
        links["USD"] = {"link": legacy, "status": getattr(obj, "aba_payway_status", "none") or "none"}
    return links


def _link_tally(objects: list[Company | Store]) -> dict:
    """Count active / broken links and name the merchants that need a hand."""
    tally = {"active": 0, "error": 0, "pending": 0, "none": 0, "configured": 0, "objects": 0, "problems": []}
    for obj in objects:
        links = _link_entries(obj)
        if not links:
            continue
        tally["objects"] += 1
        for currency, entry in links.items():
            status = (entry.get("status") or "none").lower()
            has_link = bool(entry.get("link"))
            if not has_link:
                tally["none"] += 1
                continue
            tally["configured"] += 1
            if status == "active":
                tally["active"] += 1
            elif status == "error":
                tally["error"] += 1
                tally["problems"].append(f"{getattr(obj, 'name', None) or obj.id} ({currency})")
            else:
                # "pending" and anything unrecognised: a link exists but the
                # provider has not confirmed it, so it cannot mint a QR yet.
                tally["pending"] += 1
    return tally


async def _platform_links(db: AsyncSession) -> dict:
    stores = (await db.execute(select(Store))).scalars().all()
    companies = (await db.execute(select(Company))).scalars().all()
    tally = _link_tally(list(stores) + list(companies))
    tally["merchants"] = len(stores) + len(companies)
    return tally


async def _probe_database(db: AsyncSession) -> CheckResult:
    started = time.perf_counter()
    await db.execute(select(1))
    latency = int((time.perf_counter() - started) * 1000)
    if latency > settings.health_check_slow_query_ms:
        return CheckResult(
            STATUS_DEGRADED,
            f"Responding slowly ({latency} ms)",
            f"A trivial query took {latency} ms, above the {settings.health_check_slow_query_ms} ms threshold.",
            latency,
        )
    return CheckResult(STATUS_OK, f"Responding in {latency} ms", None, latency)


async def _probe_khqr_generation(db: AsyncSession) -> CheckResult:
    """Can a cashier mint a QR and take money right now?

    Four things have to hold at once: live mode, an API key, a reachable and
    authenticating provider, and at least one merchant with an active link. A
    provider that answers but has no active merchant link still means "KHQR is
    down", which is exactly the state that used to go unnoticed.
    """
    cfg = await load_payment_settings(db)
    mode = (cfg.get("chamabapay_mode") or "mock").strip().lower()
    if mode != "live":
        return CheckResult(
            STATUS_SKIPPED,
            "ChmabaPay is in mock mode",
            "Real QR payments are disabled (CHAMABAPAY_MODE=mock). Switch the provider to live in Admin -> Settings -> Payments to take KHQR.",
        )
    api_key = (cfg.get("chamabapay_api_key") or "").strip()
    if not api_key:
        return CheckResult(
            STATUS_DOWN,
            "ChmabaPay API key is missing",
            "Live mode cannot mint a KHQR without an API key. Add one in Admin -> Settings -> Payments.",
        )

    started = time.perf_counter()
    client = ChmabaPayClient(
        mode="live",
        api_url=(cfg.get("chamabapay_api_url") or "").strip() or None,
        api_key=api_key,
    )
    try:
        stores = await client.list_stores()
    except PaymentProviderError as exc:
        return CheckResult(STATUS_DOWN, f"Cannot reach ChmabaPay: {exc}", "Every KHQR checkout will fail until the provider answers again.")
    latency = int((time.perf_counter() - started) * 1000)

    links = await _platform_links(db)
    if links["active"] == 0:
        if links["configured"] == 0:
            return CheckResult(
                STATUS_SKIPPED,
                "No merchant has connected an ABA PayWay link yet",
                "ChmabaPay is reachable; nobody can mint a KHQR until a store or company saves a link.",
                latency,
            )
        return CheckResult(
            STATUS_DOWN,
            "No merchant has an active KHQR link",
            "ChmabaPay is reachable but nobody can be paid: every store and company link is pending or in error.",
            latency,
        )

    failures = _recent_khqr_failures()
    window = settings.health_check_khqr_failure_window_minutes
    if len(failures) >= 2:
        return CheckResult(
            STATUS_DOWN,
            f"{len(failures)} KHQR requests failed in the last {window} minutes",
            f"Latest error: {failures[-1]}",
            latency,
        )
    if failures:
        return CheckResult(
            STATUS_DEGRADED,
            f"1 KHQR request failed in the last {window} minutes",
            f"Latest error: {failures[-1]}",
            latency,
        )
    return CheckResult(
        STATUS_OK,
        f"Minting for {links['active']} merchant link(s) at {len(stores)} ChmabaPay store(s)",
        None,
        latency,
    )


async def _probe_khqr_links(db: AsyncSession) -> CheckResult:
    links = await _platform_links(db)
    if links["objects"] == 0:
        return CheckResult(STATUS_SKIPPED, "No merchant has connected an ABA PayWay link yet")
    if links["error"]:
        return CheckResult(
            STATUS_DEGRADED,
            f"{links['error']} merchant link(s) failed verification",
            "Needs a fix in Admin -> Payment links: " + ", ".join(links["problems"][:5]),
        )
    if links["pending"]:
        # Onboarding is not an outage: a link awaiting ABA PayWay activation is
        # normal for a day and is listed on the payment-links page anyway.
        return CheckResult(
            STATUS_OK,
            f"{links['active']} merchant link(s) active, {links['pending']} awaiting activation",
        )
    return CheckResult(STATUS_OK, f"{links['active']} merchant link(s) active")


async def _probe_email(db: AsyncSession) -> CheckResult:
    """Is outbound mail deliverable, not just configured?"""
    cfg = await load_mail_settings(db)
    provider = resolve_provider(cfg)
    started = time.perf_counter()
    if provider == "resend":
        api_key = (cfg.get("resend_api_key") or "").strip()
        if not api_key:
            return CheckResult(STATUS_DOWN, "Resend is selected but no API key is configured", "Every signup, receipt and reminder email will fail.")
        try:
            async with httpx.AsyncClient(timeout=_probe_timeout()) as client:
                response = await client.get(RESEND_DOMAINS_ENDPOINT, headers={"Authorization": f"Bearer {api_key}"})
        except httpx.HTTPError as exc:
            return CheckResult(STATUS_DOWN, f"Cannot reach Resend: {exc.__class__.__name__}", "Outbound email is not leaving the platform.")
        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code == 401:
            return CheckResult(STATUS_DOWN, "Resend rejected the API key (401)", "Rotate the key in Admin -> Settings -> Mail.", latency)
        if response.status_code >= 500:
            return CheckResult(STATUS_DOWN, f"Resend is unhealthy ({response.status_code})", None, latency)
        if response.status_code >= 400:
            return CheckResult(STATUS_DEGRADED, f"Resend answered {response.status_code}", "The key may lack the domains scope.", latency)
        return CheckResult(STATUS_OK, "Resend accepts the API key", None, latency)

    host = (settings.smtp_host or "").strip()
    if not host:
        return CheckResult(STATUS_DOWN, "No SMTP host is configured", "Outbound email is not leaving the platform.")
    try:
        _, writer = await asyncio.wait_for(
            asyncio.open_connection(host, settings.smtp_port),
            timeout=settings.health_check_timeout_seconds,
        )
        writer.close()
        await asyncio.wait_for(writer.wait_closed(), timeout=2)
    except (OSError, asyncio.TimeoutError) as exc:
        return CheckResult(STATUS_DOWN, f"Cannot reach the SMTP relay ({host}:{settings.smtp_port})", f"{exc.__class__.__name__}: {exc}")
    latency = int((time.perf_counter() - started) * 1000)
    return CheckResult(STATUS_OK, f"SMTP relay reachable at {host}:{settings.smtp_port}", None, latency)


def _media_round_trip() -> None:
    root = settings.media_root
    os.makedirs(root, exist_ok=True)
    handle, path = tempfile.mkstemp(prefix=".health-", dir=root)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write("ok")
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


async def _probe_media(db: AsyncSession) -> CheckResult:
    del db
    started = time.perf_counter()
    try:
        await asyncio.wait_for(asyncio.to_thread(_media_round_trip), timeout=settings.health_check_timeout_seconds)
    except (OSError, asyncio.TimeoutError) as exc:
        return CheckResult(STATUS_DOWN, "Media storage is not writable", f"{exc.__class__.__name__}: {exc}")
    latency = int((time.perf_counter() - started) * 1000)
    return CheckResult(STATUS_OK, "Product images can be written", None, latency)


async def _probe_http(label: str, url: str, *, path: str = "") -> CheckResult:
    target = f"{url.rstrip('/')}{path}"
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=_probe_timeout(), follow_redirects=True) as client:
            response = await client.get(target)
    except httpx.HTTPError as exc:
        detail = f"{exc.__class__.__name__} requesting {target}"
        if isinstance(exc, httpx.TimeoutException):
            detail = f"{exc.__class__.__name__} - the host did not answer in time ({target})"
        return CheckResult(STATUS_DOWN, f"{label} is unreachable", detail)
    latency = int((time.perf_counter() - started) * 1000)
    if response.status_code >= 500:
        return CheckResult(STATUS_DOWN, f"{label} answered {response.status_code}", f"{target} is failing requests.", latency)
    if response.status_code >= 400:
        return CheckResult(STATUS_DEGRADED, f"{label} answered {response.status_code}", target, latency)
    return CheckResult(STATUS_OK, f"{label} responding ({response.status_code})", None, latency)


async def _probe_storefront(db: AsyncSession) -> CheckResult:
    del db
    if not (settings.storefront_url or "").strip():
        return CheckResult(STATUS_SKIPPED, "No storefront host is configured")
    return await _probe_http("Storefront", settings.storefront_url, path="/healthz")


async def _probe_pos_web(db: AsyncSession) -> CheckResult:
    del db
    if not (settings.frontend_url or "").strip():
        return CheckResult(STATUS_SKIPPED, "No web POS host is configured")
    return await _probe_http("Web POS", settings.frontend_url, path="/")


async def _probe_telegram(db: AsyncSession) -> CheckResult:
    del db
    token = (settings.telegram_bot_token or "").strip()
    if not settings.telegram_enabled or not token:
        return CheckResult(STATUS_SKIPPED, "Telegram alerts are not configured")
    # Two short attempts. api.telegram.org occasionally stalls on connect - a cold
    # DNS lookup, a dropped TLS handshake, a throttled route - and that used to
    # consume the whole 12s probe ceiling: the sweep recorded a bare
    # "Timed out after 12s", the next sweep recovered, and the transition log
    # filled with "down for 12s" flaps that never paged anyone. A retry inside a
    # 4s budget absorbs the blip; a real outage still reports itself, now with
    # the phase that failed instead of a generic ceiling timeout.
    budget = max(2, min(4, settings.health_check_timeout_seconds // 3))
    timeout = httpx.Timeout(connect=budget, read=budget, write=budget, pool=budget)
    started = time.perf_counter()
    failures: list[str] = []
    for attempt in range(TELEGRAM_PROBE_ATTEMPTS):
        if attempt:
            await asyncio.sleep(0.5)
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(f"{TELEGRAM_API_BASE}/bot{token}/getMe")
        except httpx.TimeoutException as exc:
            failures.append(f"{exc.__class__.__name__} after {budget}s")
            continue
        except httpx.HTTPError as exc:
            failures.append(f"{exc.__class__.__name__}: {exc}"[:200])
            continue
        latency = int((time.perf_counter() - started) * 1000)
        if response.status_code != 200:
            return CheckResult(
                STATUS_DEGRADED,
                "Telegram rejected the bot token",
                f"getMe answered {response.status_code}.",
                latency,
            )
        return CheckResult(STATUS_OK, "Bot token accepted", None, latency)
    spent = int((time.perf_counter() - started) * 1000)
    return CheckResult(
        STATUS_DEGRADED,
        "Cannot reach the Telegram API",
        f"{TELEGRAM_PROBE_ATTEMPTS} attempts failed: {'; '.join(failures)}"[:400],
        spent,
    )


async def _probe_ai(db: AsyncSession) -> CheckResult:
    """Is an AI provider configured with a usable key?

    Settings live in ``platform_settings`` (Admin -> Settings -> AI) with the env
    vars as a fallback. Reading ``settings`` alone made this check report
    "skipped" on every deployment that configured AI from the admin panel - the
    check was answering a question nobody had asked. The provider is never
    called: proving a paid key works would cost money on every sweep.
    """
    cfg = await load_ai_settings(db)
    provider, model = resolve_ai_provider(cfg)
    if provider is None:
        configured = (cfg.get("ai_provider") or "").strip()
        if configured:
            return CheckResult(
                STATUS_DEGRADED,
                f"Unknown AI provider '{configured}'",
                "Pick ChatGPT, DeepSeek or Claude in Admin -> Settings -> AI.",
            )
        return CheckResult(STATUS_SKIPPED, "No AI provider is configured")
    if not (cfg.get("ai_api_key") or "").strip():
        return CheckResult(
            STATUS_DEGRADED,
            f"{provider.label} is selected but no API key is set",
            "AI drafting and the support assistant will fail until a key is saved in Admin -> Settings -> AI.",
        )
    return CheckResult(STATUS_OK, f"{provider.label} configured ({model})")


CHECKS: tuple[Check, ...] = (
    Check(
        "database",
        "Database",
        "infrastructure",
        "critical",
        _probe_database,
        impact="nothing can be saved or read - sales, stock and sign-ins all depend on it",
        remedy="check the database container and the host's disk space",
    ),
    Check(
        "khqr_generation",
        "KHQR checkout",
        "payments",
        "critical",
        _probe_khqr_generation,
        impact="merchants cannot take QR payments",
        remedy="check pay.chmaba.com, then the ChmabaPay key in Admin -> Settings -> Payments",
    ),
    Check(
        "khqr_links",
        "Merchant payment links",
        "payments",
        "warning",
        _probe_khqr_links,
        impact="the named merchants cannot take QR payments until their link is fixed",
        remedy="press Re-verify on the failing link in Admin -> Payment links, or have the merchant re-save it in Settings -> Bank & KHQR",
    ),
    Check(
        "email_outbound",
        "Outbound email",
        "delivery",
        "warning",
        _probe_email,
        impact="sign-up codes, receipts and reminders are not being delivered",
        remedy="check the mail provider and its key in Admin -> Settings -> Mail",
    ),
    Check(
        "media_storage",
        "Media storage",
        "infrastructure",
        "warning",
        _probe_media,
        impact="product images cannot be uploaded or replaced",
        remedy="check disk space and write permission on the media volume",
    ),
    Check(
        "storefront",
        "Storefront",
        "clients",
        "warning",
        _probe_storefront,
        impact="customers cannot open the online storefront",
        remedy="check the storefront container, then STOREFRONT_URL",
    ),
    Check(
        "pos_web",
        "Web POS",
        "clients",
        "warning",
        _probe_pos_web,
        impact="staff cannot open the web POS",
        remedy="check the front container, then FRONTEND_URL",
    ),
    Check(
        "telegram",
        "Telegram alerts",
        "delivery",
        "info",
        _probe_telegram,
        impact="this chat will stop receiving alerts",
        remedy="check TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID",
    ),
    Check(
        "ai_assistant",
        "AI assistant",
        "integrations",
        "info",
        _probe_ai,
        impact="AI drafting and the support assistant may fail",
        remedy="check the AI provider key in Admin -> Settings -> AI",
    ),
)


async def _run_probe(check: Check, db: AsyncSession) -> CheckResult:
    """Run one probe, turning a crash or a hang into a result.

    A probe raising must never abort the sweep: the remaining dependencies still
    have to be checked, and "it threw" is itself a reportable state.
    """
    try:
        return await asyncio.wait_for(check.probe(db), timeout=settings.health_check_timeout_seconds)
    except asyncio.TimeoutError:
        return CheckResult(STATUS_DOWN, f"Timed out after {settings.health_check_timeout_seconds}s", "The probe did not answer in time.")
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # a broken probe is a finding, not a crash
        logger.exception("health probe %s failed", check.name)
        return CheckResult(STATUS_DOWN, f"Probe error: {exc.__class__.__name__}", str(exc)[:400])


def _needs_alert(check: Check, row: SystemHealthCheck) -> bool:
    """Which failures are worth waking the operations chat for.

    A warning that is merely degraded is visible in the admin panel but does not
    page; a critical one does. Everything still has to survive
    ``health_check_alert_after_failures`` sweeps.
    """
    if row.status == STATUS_DOWN:
        return True
    return row.status == STATUS_DEGRADED and check.severity == "critical"


def paging_enabled() -> bool:
    """Whether this process may send a health alert to the operations chat.

    Same rule as ``app.telegram.alerts_enabled``, kept as a named helper because
    the sweep has to decide before formatting a message. A development or test
    instance probes whatever its own ``.env`` names - MailHog on 127.0.0.1:1025,
    the Vite dev server on localhost:5173 - so paging from one of those reports
    an outage that exists only on that machine (the 12 Nov 2026 "SMTP relay
    down" alert). The sweep still records every state everywhere; only sending
    is withheld.
    """
    return alerts_enabled()


def _cooldown_active(row: SystemHealthCheck, now: datetime) -> bool:
    if row.alerted_at is None:
        return False
    cooldown = timedelta(minutes=max(1, settings.health_check_alert_cooldown_minutes))
    return (now - row.alerted_at) < cooldown


def _local_time(moment: datetime) -> str:
    try:
        zone = ZoneInfo(settings.telegram_digest_timezone)
    except ZoneInfoNotFoundError:
        zone = timezone.utc
    return moment.astimezone(zone).strftime("%d %b %Y, %H:%M %Z")


def _alert_footer() -> str:
    if (settings.platform_admin_url or "").strip():
        return f"\n{(settings.platform_admin_url or '').strip().rstrip('/')}/health"
    return ""


def _human_duration(seconds: float) -> str:
    """``38s``, ``4m``, ``2h 05m`` - a duration, not a number of seconds."""
    total = max(0, int(seconds))
    if total < 90:
        return f"{total}s"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes}m"
    hours, mins = divmod(minutes, 60)
    return f"{hours}h {mins:02d}m" if mins else f"{hours}h"


@dataclass(frozen=True)
class _AlertItem:
    """A failure captured for the message, independent of the ORM session.

    Built before the commit on purpose: reading an expired row afterwards would
    need a lazy refresh, which async SQLAlchemy cannot do inside a formatter.
    ``since`` is when the check went bad, so the reader learns the duration - the
    difference between "it just blipped" and "this has been broken all morning".
    """

    name: str
    label: str
    status: str
    summary: str
    detail: str | None
    impact: str = ""
    remedy: str = ""
    since: datetime | None = None


def _format_alert_message(items: list[_AlertItem], now: datetime) -> str:
    """The message someone reads on their phone, not a status dump.

    Order is deliberate: what broke, what it costs the business, the cause, how
    long, then the one action. The check's internal name appears nowhere - it is
    on the admin page for whoever needs it.
    """
    if len(items) == 1:
        headline = f"\U0001F534 Chmaba alert \u00b7 {items[0].label} is {items[0].status}"
    else:
        headline = f"\U0001F534 Chmaba alert \u00b7 {len(items)} checks need attention"
    lines = [headline]
    for index, item in enumerate(items, start=1):
        lines.append("")
        prefix = f"{index}. " if len(items) > 1 else ""
        lines.append(f"{prefix}{item.label} \u2014 {item.summary}")
        if item.impact:
            lines.append(f"   What it means: {item.impact}.")
        if item.detail:
            lines.append(f"   Detail: {item.detail[:200]}")
        if item.since:
            lines.append(f"   Down for {_human_duration((now - item.since).total_seconds())}.")
        if item.remedy:
            lines.append(f"   What to do: {item.remedy}.")
    lines.append("")
    lines.append(f"Checked {_local_time(now)}")
    return "\n".join(lines) + _alert_footer()


def _format_recovery_message(items: list[_AlertItem], now: datetime) -> str:
    """Say what works again and for how long it did not, so the all-clear is useful.

    The summary of an ``ok`` result is already a plain statement of recovery
    ("Storefront responding (200)"), so it is quoted rather than the failure that
    preceded it - nobody needs the old cause repeated in the all-clear.
    """
    if len(items) == 1:
        lines = [f"\U0001F7E2 Chmaba recovered \u00b7 {items[0].label}", ""]
    else:
        lines = [f"\U0001F7E2 Chmaba recovered \u00b7 {len(items)} checks", ""]
    for item in items:
        duration = ""
        if item.since:
            duration = f" It was down for {_human_duration((now - item.since).total_seconds())}."
        if len(items) == 1:
            lines.append(f"{item.summary}.{duration}")
        else:
            lines.append(f"\u2022 {item.label} \u2014 {item.summary}.{duration}")
    lines.append("")
    lines.append(f"Checked {_local_time(now)}")
    return "\n".join(lines) + _alert_footer()


async def run_checks(db: AsyncSession, *, trigger: str = "schedule", alert: bool = True, events: int = 25) -> dict:
    """Run every probe, record the result and page on a sustained failure.

    ``trigger`` is ``schedule`` (the in-process worker), ``manual`` (the admin
    "Run now" button) or ``startup``. Only a scheduled sweep in production
    alerts, so an operator refreshing the page never triggers a page and a
    developer's local instance cannot page the real operations chat. ``events``
    controls how much transition history the returned snapshot carries.
    """
    existing = {row.name: row for row in (await db.execute(select(SystemHealthCheck))).scalars().all()}
    now = utcnow()
    to_alert: list[_AlertItem] = []
    to_announce_recovery: list[_AlertItem] = []
    threshold = max(1, settings.health_check_alert_after_failures)

    for check in CHECKS:
        result = await _run_probe(check, db)
        row = existing.get(check.name)
        if row is None:
            row = SystemHealthCheck(name=check.name, status=STATUS_UNKNOWN, consecutive_failures=0, checked_at=now, changed_at=now)
            db.add(row)
            previous = None
        else:
            previous = row.status

        row.label = check.label
        row.category = check.category
        row.severity = check.severity
        row.status = result.status
        row.summary = result.summary
        row.detail = result.detail
        row.latency_ms = result.latency_ms
        row.checked_at = now
        if result.status in UNHEALTHY_STATUSES:
            row.consecutive_failures = (row.consecutive_failures or 0) + 1
        else:
            row.consecutive_failures = 0

        # Capture when the failure started before the transition overwrites it:
        # the recovery message reports the outage's real length.
        bad_since = row.changed_at if previous in UNHEALTHY_STATUSES else None
        # Whether anyone was actually told. A blip that never reached the alert
        # threshold must not later produce a "recovered" message about an incident
        # nobody heard of - that is noise pretending to be information.
        was_announced = row.alerted_at is not None

        if previous != result.status:
            row.changed_at = now
            db.add(
                SystemHealthEvent(
                    check_name=check.name,
                    previous_status=previous,
                    status=result.status,
                    summary=result.summary,
                    detail=result.detail,
                    created_at=now,
                )
            )
            if result.status == STATUS_OK and previous in UNHEALTHY_STATUSES:
                row.alerted_at = None
                if was_announced:
                    to_announce_recovery.append(
                        _AlertItem(
                            check.name,
                            check.label,
                            result.status,
                            result.summary,
                            result.detail,
                            impact=check.impact,
                            remedy=check.remedy,
                            since=bad_since,
                        )
                    )
            elif previous in UNHEALTHY_STATUSES and result.status == STATUS_SKIPPED:
                # The integration was switched off; that is a resolution, not a
                # new alarm, and it must not keep the old alert open.
                row.alerted_at = None

        if (
            alert
            and trigger == "schedule"
            and paging_enabled()
            and _needs_alert(check, row)
            and row.consecutive_failures >= threshold
            and not _cooldown_active(row, now)
        ):
            to_alert.append(
                _AlertItem(
                    check.name,
                    check.label,
                    result.status,
                    result.summary,
                    result.detail,
                    impact=check.impact,
                    remedy=check.remedy,
                    since=row.changed_at or now,
                )
            )

    cutoff = now - timedelta(days=max(1, settings.health_check_event_retention_days))
    await db.execute(delete(SystemHealthEvent).where(SystemHealthEvent.created_at < cutoff))
    await db.commit()

    if to_alert:
        sent = await send_telegram_message(_format_alert_message(to_alert, now))
        if sent:
            # Update by statement: the rows are expired after the commit and
            # ``alert_count + 1`` has to happen in the database anyway.
            await db.execute(
                update(SystemHealthCheck)
                .where(SystemHealthCheck.name.in_([item.name for item in to_alert]))
                .values(alerted_at=now, alert_count=SystemHealthCheck.alert_count + 1)
            )
            await db.commit()
    if to_announce_recovery:
        await send_telegram_message(_format_recovery_message(to_announce_recovery, now))

    return await snapshot(db, events=events)


PAYMENT_SMOKE_CHECK = "khqr_smoke"
PAYMENT_SMOKE_CURRENCY = "USD"


async def _store_smoke_result(db: AsyncSession, result: CheckResult) -> None:
    """Write the smoke result into the same board the sweep maintains."""
    now = utcnow()
    row = await db.get(SystemHealthCheck, PAYMENT_SMOKE_CHECK)
    if row is None:
        row = SystemHealthCheck(
            name=PAYMENT_SMOKE_CHECK,
            label="KHQR smoke test",
            category="payments",
            severity="critical",
            status=STATUS_UNKNOWN,
            consecutive_failures=0,
            checked_at=now,
            changed_at=now,
        )
        db.add(row)
        previous = None
    else:
        previous = row.status
    row.status = result.status
    row.summary = result.summary
    row.detail = result.detail
    row.latency_ms = result.latency_ms
    row.checked_at = now
    if result.status in UNHEALTHY_STATUSES:
        row.consecutive_failures = (row.consecutive_failures or 0) + 1
    else:
        row.consecutive_failures = 0
    if previous != result.status:
        row.changed_at = now
        db.add(
            SystemHealthEvent(
                check_name=PAYMENT_SMOKE_CHECK,
                previous_status=previous,
                status=result.status,
                summary=result.summary,
                detail=result.detail,
                created_at=now,
            )
        )
    await db.commit()


async def payment_smoke_due(db: AsyncSession) -> bool:
    """True when the last real payment test is old enough to run again.

    Checked before minting so a redeploy does not create a QR on every restart.
    """
    row = await db.get(SystemHealthCheck, PAYMENT_SMOKE_CHECK)
    if row is None or row.checked_at is None:
        return True
    age = (utcnow() - row.checked_at).total_seconds()
    return age >= settings.health_check_payment_smoke_interval_seconds * 0.9


def _format_smoke_message(result: CheckResult, state: dict, now: datetime) -> str:
    """The payment-test note: did payments work, and is anything else still broken?

    Two rules make this readable. A result is only called a problem once it has
    survived two sweeps - otherwise every deploy's warm-up window would be
    announced as an outage. And the payment test's internal identifier is left
    out: it means nothing to the reader and is on the admin page if it is needed.
    """
    settled = [
        check
        for check in state["checks"]
        if check["status"] in UNHEALTHY_STATUSES
        and check["consecutive_failures"] >= 2
        and check["name"] != PAYMENT_SMOKE_CHECK
    ]
    if result.status == STATUS_OK and not settled:
        headline = "\U0001F9EA Chmaba payment check \u00b7 all clear"
    elif result.status == STATUS_OK:
        noun = "check needs" if len(settled) == 1 else "checks need"
        headline = f"\u26A0\uFE0F Chmaba payment check \u00b7 {len(settled)} {noun} attention"
    else:
        headline = "\U0001F534 Chmaba payment check \u00b7 payment test FAILED"

    if result.status == STATUS_OK:
        payment_line = "Payment test: passed \u2014 minted a test QR through ChmabaPay; no payment row was written. Nothing was charged."
    else:
        payment_line = f"Payment test: {result.summary}. Merchants cannot take QR payments right now."
    lines = [headline, "", payment_line]

    if settled:
        lines.append("")
        lines.append("Also broken:")
        for check in settled:
            suffix = f" - {check['detail'][:120]}" if check.get("detail") else ""
            lines.append(f"\u2022 {check['label']}: {check['summary']}{suffix}")
    elif result.status == STATUS_OK:
        healthy = sum(1 for check in state["checks"] if check["status"] == STATUS_OK)
        lines.append(f"Everything else is healthy ({healthy} checks).")

    lines.append("")
    lines.append(f"Checked {_local_time(now)}")
    return "\n".join(lines) + _alert_footer()


async def run_payment_smoke(db: AsyncSession, *, notify: bool = True) -> dict:
    """Mint a test QR through ChmabaPay's internal probe and post the outcome.

    The scheduled sweep proves ChmabaPay answers; this proves the mint path
    works with the live key. It goes through the platform's own probe endpoint
    rather than creating a payment, so no row lands in any store, nothing
    expires, and no ``payment.expired`` webhook fires. The endpoint always uses
    one internal store and never a merchant's store.

    ``notify`` is ignored outside production for the same reason the sweep is:
    a development instance must not page the operations chat.
    """
    notify = notify and paging_enabled()
    cfg = await load_payment_settings(db)
    mode = (cfg.get("chamabapay_mode") or "mock").strip().lower()
    if mode != "live":
        result = CheckResult(STATUS_SKIPPED, "ChmabaPay is in mock mode", "No real QR is minted in mock mode.")
        await _store_smoke_result(db, result)
        return {"status": result.status, "summary": result.summary, "notified": False}

    api_key = (cfg.get("chamabapay_api_key") or "").strip()
    if not api_key:
        result = CheckResult(STATUS_DOWN, "ChmabaPay API key is missing", "The payment test cannot run without a key.")
        await _store_smoke_result(db, result)
        state = await snapshot(db)
        if notify:
            await send_telegram_message(_format_smoke_message(result, state, utcnow()))
        return {"status": result.status, "summary": result.summary, "notified": bool(notify)}

    client = ChmabaPayClient(
        mode="live",
        api_url=(cfg.get("chamabapay_api_url") or "").strip() or None,
        api_key=api_key,
    )
    started = time.perf_counter()
    try:
        probe = await client.internal_probe(
            amount=Decimal(str(settings.health_check_payment_smoke_amount_usd)),
            currency=PAYMENT_SMOKE_CURRENCY,
            hosted_qr=settings.chamabapay_internal_probe_hosted_qr,
        )
    except PaymentProviderError as exc:
        latency = int((time.perf_counter() - started) * 1000)
        result = CheckResult(
            STATUS_DOWN,
            f"Could not mint a test QR: {exc}",
            "ChmabaPay's internal payment probe failed.",
            latency,
        )
        # Feed the same signal the checkout path uses, so the regular sweep and
        # the dashboard agree with this result immediately.
        record_khqr_failure(str(exc))
        await _store_smoke_result(db, result)
        state = await snapshot(db)
        if notify:
            await send_telegram_message(_format_smoke_message(result, state, utcnow()))
        return {"status": result.status, "summary": result.summary, "notified": bool(notify)}

    record_khqr_success()
    latency = int((time.perf_counter() - started) * 1000)
    currency = str(probe.get("currency") or PAYMENT_SMOKE_CURRENCY)
    amount = str(probe.get("amount") or settings.health_check_payment_smoke_amount_usd)
    store = str(probe.get("store") or "the platform store")
    result = CheckResult(
        STATUS_OK,
        f"Minted a {currency} {amount} test QR",
        f"Store {store}; hosted={bool(probe.get('hosted'))}. No payment row was written; the QR expires unused.",
        latency,
    )
    await _store_smoke_result(db, result)
    state = await snapshot(db)
    notified = False
    # The probe passing is the normal state; an "all clear" is noise in the
    # operations chat. Failures and degradations still page. Set
    # HEALTH_CHECK_PAYMENT_SMOKE_NOTIFY_SUCCESS=true to restore the success note.
    if notify and (
        settings.health_check_payment_smoke_notify_success
        or result.status != STATUS_OK
    ):
        notified = await send_telegram_message(_format_smoke_message(result, state, utcnow()))
    return {"status": result.status, "summary": result.summary, "notified": notified}


async def snapshot(db: AsyncSession, *, events: int = 25) -> dict:
    """The current state plus the most recent transitions, for the admin page.

    Returns plain dictionaries rather than ORM rows: ``run_checks`` calls this
    right after a commit, and an expired entity would need a lazy refresh that
    async SQLAlchemy cannot perform outside the greenlet of an awaited query.
    ``populate_existing`` makes the SELECT itself refresh every column.
    """
    rows = list(
        (await db.execute(select(SystemHealthCheck).execution_options(populate_existing=True))).scalars().all()
    )
    event_rows = list(
        (
            await db.execute(
                select(SystemHealthEvent)
                .order_by(SystemHealthEvent.created_at.desc())
                .limit(max(1, events))
            )
        )
        .scalars()
        .all()
    )
    now = utcnow()
    rows.sort(key=lambda row: (SEVERITY_ORDER.get(row.severity, 9), STATUS_ORDER.get(row.status, 9), row.label))
    checks = [
        {
            "name": row.name,
            "label": row.label,
            "category": row.category,
            "severity": row.severity,
            "status": row.status,
            "summary": row.summary,
            "detail": row.detail,
            "latency_ms": row.latency_ms,
            "consecutive_failures": row.consecutive_failures,
            "checked_at": row.checked_at,
            "changed_at": row.changed_at,
        }
        for row in rows
    ]
    history = [
        {
            "id": event.id,
            "check_name": event.check_name,
            "previous_status": event.previous_status,
            "status": event.status,
            "summary": event.summary,
            "detail": event.detail,
            "created_at": event.created_at,
        }
        for event in event_rows
    ]
    newest = max((row.checked_at for row in rows), default=None)
    stale_after = max(60, settings.health_check_interval_seconds * 3)
    return {
        "generated_at": now,
        "overall_status": overall_status({row.status for row in rows}),
        "stale": newest is None or (now - newest).total_seconds() > stale_after,
        "last_checked_at": newest,
        "checks": checks,
        "events": history,
    }


def overall_status(statuses: set[str]) -> str:
    """One word for the dashboard: down beats degraded beats everything else."""
    if not statuses:
        return STATUS_UNKNOWN
    if STATUS_DOWN in statuses:
        return STATUS_DOWN
    if STATUS_DEGRADED in statuses:
        return STATUS_DEGRADED
    return STATUS_OK


async def health_summary(db: AsyncSession) -> dict:
    """Cheap counts for the public ``/health`` endpoint.

    Deliberately names nothing: the endpoint is unauthenticated, and "which
    tenant link is broken" is not public information.
    """
    rows = list((await db.execute(select(SystemHealthCheck.name, SystemHealthCheck.status))).all())
    down = sum(1 for _, status in rows if status == STATUS_DOWN)
    degraded = sum(1 for _, status in rows if status == STATUS_DEGRADED)
    if not rows:
        overall = STATUS_UNKNOWN
    elif down:
        overall = STATUS_DOWN
    elif degraded:
        overall = STATUS_DEGRADED
    else:
        overall = STATUS_OK
    return {"overall": overall, "down": down, "degraded": degraded, "checks": len(rows)}
