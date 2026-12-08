# Platform health monitoring

Chmaba's `/api/v1/health` only ever answered for the database. A payment
provider that stopped issuing KHQR codes, a mail relay that refused mail or a
storefront that was down all looked exactly like a quiet afternoon: the API was
up, cashiers got a 502, and the platform team found out when a merchant called.

This document describes the self-monitoring that closes that gap: what is
checked, how a failure becomes an alert, and what an operator sees.

## What is checked

A single in-process sweep probes every dependency the product sells through. A
check is one row in `system_health_checks`, rewritten by each sweep.

| Check | Severity | What it proves |
| --- | --- | --- |
| `database` | critical | The API can run a query, and it is not pathologically slow. |
| `khqr_generation` | critical | A cashier can mint a KHQR right now: live mode, API key, ChmabaPay reachable and authenticating, at least one merchant with an active link, and no recent failed QR attempts. |
| `khqr_links` | warning | No merchant link is sitting in `error`. Links `pending` activation are normal onboarding and are reported, not alarmed. |
| `email_outbound` | warning | The selected transport accepts us: Resend answers an authenticated request, or the SMTP relay accepts a TCP connection. |
| `media_storage` | warning | A product image can be written to and deleted from the media root. |
| `storefront` | warning | The configured storefront host answers `/healthz`. Skipped when `STOREFRONT_URL` is blank. |
| `pos_web` | warning | The web POS origin answers. Skipped when `FRONTEND_URL` is blank. |
| `telegram` | info | The bot token is accepted. `getMe` is attempted twice with a short connect/read budget, because `api.telegram.org` occasionally stalls for several seconds; only two failures read `degraded`. Skipped when Telegram is not configured. |
| `ai_assistant` | info | An AI provider and key are configured, read from Admin -> Settings -> AI with the env vars as a fallback. Never calls the paid provider. |

`khqr_generation` is the check that matters most, and it is deliberately judged
from two sides:

1. **Actively** — the sweep calls ChmabaPay, so a provider outage or a revoked
   key is noticed without waiting for a merchant to try.
2. **Passively** — every failed `create_payment` in the POS, storefront and
   billing checkout paths is recorded through `record_khqr_success()` /
   `record_khqr_failure()` in `app/services/health.py`. One failure in the window
   reads `degraded`; two or more read `down`. A mint that succeeded *after* the
   last failure clears the streak, so a provider that recovered is not reported
   red for the rest of the window. This is what catches the case the provider
   itself reports as healthy while cashiers still cannot sell.

A check that is deliberately not running reports `skipped`, never `down`: mock
payments, an unconfigured storefront host and a missing Telegram bot are valid
configurations, not outages.

### Why a probe says "timed out"

`_run_probe` caps every probe at `HEALTH_CHECK_TIMEOUT_SECONDS` (12s by default),
but each outbound probe uses a budget a couple of seconds *below* that ceiling.
When both were 12s the outer cap usually won the race, so the board could only
ever say "Timed out after 12s" - and a one-sweep connect stall read exactly like
a real outage, then recovered two minutes later. That was the "Telegram alerts
down for 12s" pattern in the transitions log: `api.telegram.org` occasionally
stalls on DNS or the TLS handshake from the API container, which is a network
blip, not a broken bot.

The Telegram probe is the one that flaps in practice, so it retries `getMe` once
inside a 4s connect/read budget. A failure now names the phase (`ConnectTimeout`,
`ReadTimeout`, `ConnectError`) in the card's detail, and one blip no longer
changes the recorded state. The trade-off is deliberate: a genuinely slow
provider is reported before the full 12s ceiling instead of after it.


## Two-hourly payment test

The sweep proves ChmabaPay answers; it does not prove the mint path works with the
live key. So once every two hours the API calls ChmabaPay's internal payment probe,
which mints a `0.10 USD` test QR against **one platform-owned internal store**
(the probe's own store, never a merchant's store), and posts the result to the
internal Chmaba Telegram group - whether it passed or failed:

```
🧪 Chmaba payment check
Payment test: OK - Minted a USD 0.10 test QR
Platform: all 9 checks healthy
Checked 24 Oct 2026, 15:00 +07
```

The probe writes no `Payment` row: nothing appears in any store's history, the
expiry sweep has nothing to find, and no `payment.expired` webhook fires. The QR
is never paid, so nothing is charged. A failed mint marks the `khqr_smoke` check
down, pages the same group, and feeds the same recent-failure signal the checkout
path uses, so the regular sweep agrees immediately.

It runs only in live mode. In mock mode the check is recorded as `skipped` and
nothing is posted, which keeps development and CI quiet. A redeploy does not mint
another QR: the test is skipped while the last run is younger than the interval.

Admin -> System health has a **Test payment** action that runs the same probe on
demand. It never pages the operations chat - only a scheduled run may - and it is
audited as `system_health.payment_test`. Without it an operator who has just fixed
a key or a link would watch a red row for up to two hours with no way to confirm.

### Reading a failed payment test

The note names the phase that failed, so an operator can tell a slow provider from
a refused token without opening the logs:

| Note | What happened | What to do |
| --- | --- | --- |
| `did not answer within 15s (ReadTimeout)` | ChmabaPay accepted the connection but the mint (which calls ABA PayWay) did not finish. | Usually transient: the probe retries once, so a page here means two slow attempts. Check pay.chmaba.com and the ABA side. |
| `request failed (ConnectError: …)` | The API could not open a connection at all - DNS, TLS or routing from the API container. | Check pay.chmaba.com from the host and the container's egress. |
| `answered with an unreadable body (not JSON)` | A 200 that was not the probe's JSON - a gateway or error page. | The endpoint was moved or is being intercepted; check pay.chmaba.com for a deploy. |
| `ChmabaPay request failed (502)` | ChmabaPay answered and the status was a 5xx. | ChmabaPay is unhealthy. |
| `ChmabaPay rejected the request (…)` | The provider's own rejection detail (token, link, body). | Fix what the detail names. |

Only the probe is retried. `create_payment` never retries, because a duplicate
charge is worse than a failed one - ChmabaPay's idempotency key is the only retry
authority.

### A merchant link in `error`

`khqr_links` is stored state, not a live probe: a link reads `error` from the
moment ChmabaPay refused it at registration until someone re-verifies it, and it
stays red across sweeps. **Admin -> Payment links** lists every saved link per
currency (a merchant can hold a USD and a KHR link at once) and its **Re-verify**
action re-registers the link through the same path the merchant's "Test
connection" uses, so a cleared link is genuinely active. **Approve** only moves the
review label and never talks to the provider.

When the saved URL itself is wrong, a **super admin** can replace it with **Edit**.
That is deliberately narrower than the rest of the page: this value decides where
the merchant's money is deposited, so it is super-admin only, the new link is
validated by ChmabaPay before it is stored, and `admin.payment_link_changed` keeps
the previous and new URL in the audit log. The action never clears a link - a
merchant who wants to disconnect does that in their own settings.

The note names only problems that have survived **two** sweeps. A warm-up failure
right after a deploy is visible on the admin page but is not announced as
"Storefront down" in the payment-test summary:

```
🧪 Chmaba payment check · all clear

Payment test: passed - minted a USD 0.10 test QR and read it back. Nothing was charged.
Everything else is healthy (10 checks).

Checked 24 Oct 2026, 15:00 +07
https://admin.chmaba.com/health
```

When something real is also broken:

```
⚠️ Chmaba payment check · 1 check(s) need attention

Payment test: passed - ...

Also broken:
• Storefront: Storefront is unreachable - ConnectError requesting https://shops.chmaba.com/healthz
```

The test's internal payment id is deliberately not printed: it means nothing to the
reader, and the admin page has it when someone actually needs it.

## How a failure becomes an alert

- The worker (`_run_health_sweep` in `app/main.py`) sweeps on
  `HEALTH_CHECK_INTERVAL_SECONDS`. The **first sweep after a restart is silent**:
  a container that has just come up is still warming DNS and routes, and
  announcing "Storefront down" two minutes after every deploy teaches people to
  ignore the channel.
- A check must fail `HEALTH_CHECK_ALERT_AFTER_FAILURES` sweeps in a row before it
  pages. With the defaults that is about four minutes, which ignores a single
  blip.
- Only checks that were actually paged get a recovery message. A blip that never
  reached the threshold must not produce "recovered" from an incident nobody
  heard about.
- `critical` checks page while `degraded`; `warning` checks only page when fully
  `down`; `info` checks never page. Everything is still visible on the admin page.
- A dependency that stays down pages at most once per
  `HEALTH_CHECK_ALERT_COOLDOWN_MINUTES`.
- One aggregated Telegram message describes the whole sweep, not one message per
  check.
- Only a scheduled sweep alerts. The admin "Run checks now" button probes without
  paging anyone.
- Only a **production** deployment pages. A development or test instance keeps
  sweeping and records the same board, but never sends: it inherits the real
  Telegram token and probes whatever its own `.env` names (MailHog on
  `127.0.0.1:1025`, Vite on `localhost:5173`), so without this guard a laptop
  would page the operations chat about services that only exist on that laptop.
  The 12 Nov 2026 "SMTP relay down" alert was exactly that. Paging is decided by
  `ENVIRONMENT`, which `deploy/docker-compose.prod.yml` pins to `production`.
  The same rule is enforced inside `send_telegram_message` (`app/telegram.py`),
  so activity forwarding, the daily digest and the billing-worker alert stay
  quiet on a local instance too - not just health alerts.
- Every Telegram message, from every sender, ends with a
  `Source: <API_PUBLIC_URL> (<environment>)` line. It is the deployment that
  actually sent it, so a report can never be mistaken for one from a laptop: a
  local origin (`127.0.0.1`/`localhost`) next to `production` means someone ran
  the API with production settings on a machine that is not the server.

Messages are written for the person holding the phone, not for the repository:

```
🔴 Chmaba alert · KHQR checkout is down

KHQR checkout: ChmabaPay request failed (502)
   What it means: merchants cannot take QR payments.
   Detail: Every KHQR checkout will fail until the provider answers again.
   Down for 4m.
   What to do: check pay.chmaba.com, then the ChmabaPay key in Admin -> Settings -> Payments.

Checked 24 Oct 2026, 14:18 +07
https://admin.chmaba.com/health

Source: https://chmaba.com (production)
```

The business impact and the single next action come from the check definition
(`Check.impact`, `Check.remedy`), never from the probe's own vocabulary.

Every state change is appended to `system_health_events`, so the admin page can
show the incident history ("KHQR checkout down 14:02 → recovered 14:09").
Retention is `HEALTH_CHECK_EVENT_RETENTION_DAYS`.

## What an operator sees

- **Admin → System health** (`/health`): the overall state, four counts that
  double as filters (down, degraded, healthy, not configured), every check
  grouped by category with latency and how long an unhealthy one has been bad,
  and the recent transitions. The transition table can be filtered by state
  (all, down, degraded, recovered) and by dependency, and its "Lasted" column
  says how long that state held - so a `down → ok` pair two minutes apart reads
  as a 12s blip rather than an incident. The page refreshes itself every 30
  seconds while the tab is visible. The "Run checks now" button forces a sweep;
  it is audited as `system_health.run`.
- **Admin → Overview**: the badge used to say "All systems operational" no
  matter what. It now reads the last sweep, turns yellow or red when a dependency
  is degraded or down, and links to the health page.
- **Admin → Needs attention**: a `system_health` item is prepended only while
  something is unhealthy, so a healthy platform adds no noise.
- **`GET /api/v1/health`**: adds a `dependencies` summary (`overall`, `down`,
  `degraded`, `checks`) without naming anything, because the route is public. It
  still answers `200` when a dependency is down: the container healthcheck polls
  it every 10 seconds, and a red dependency must page a human rather than restart
  the API in a loop.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `HEALTH_CHECK_WORKER_ENABLED` | `true` | Turn the in-process sweep off, e.g. when an external monitor replaces it. |
| `HEALTH_CHECK_INTERVAL_SECONDS` | `120` | Sweep cadence. |
| `HEALTH_CHECK_TIMEOUT_SECONDS` | `12` | Per-probe ceiling; outbound HTTP probes finish about two seconds earlier so they can report what stalled instead of a bare "timed out". |
| `HEALTH_CHECK_ALERT_AFTER_FAILURES` | `2` | Consecutive bad sweeps before paging. |
| `HEALTH_CHECK_ALERT_COOLDOWN_MINUTES` | `30` | Minimum gap between pages for one check. |
| `HEALTH_CHECK_EVENT_RETENTION_DAYS` | `90` | Transition history kept. |
| `HEALTH_CHECK_KHQR_FAILURE_WINDOW_MINUTES` | `15` | How far back a failed QR request counts. |
| `HEALTH_CHECK_SLOW_QUERY_MS` | `1500` | Database latency that reads `degraded`. |
| `HEALTH_CHECK_PAYMENT_SMOKE_ENABLED` | `true` | Two-hourly real payment test against the one internal platform store. |
| `HEALTH_CHECK_PAYMENT_SMOKE_INTERVAL_SECONDS` | `7200` | How often the payment test runs. |
| `HEALTH_CHECK_PAYMENT_SMOKE_AMOUNT_USD` | `0.10` | Amount of the throwaway test QR. |
| `CHAMABAPAY_INTERNAL_PROBE_TOKEN` | blank | Scoped token for ChmabaPay's `/internal/payment-probe`; the smoke reports down while it is blank. |
| `CHAMABAPAY_INTERNAL_PROBE_HOSTED_QR` | `true` | Keep the smoke on ABA's real mint path; `false` makes no outbound ABA call. |
| `PLATFORM_ADMIN_URL` | blank | Deep link appended to alerts, e.g. `https://admin.chmaba.com`. |

The sweep runs in-process, like the billing and mailing workers. The production
container starts a single uvicorn process, so one sweep runs per deployment. If
the API is ever scaled to multiple replicas, each replica would sweep and page;
guard the sweep with a Postgres advisory lock (the billing lifecycle in
`app/main.py` shows the pattern) before scaling.

## Adding a check

Add a probe to `CHECKS` in `app/services/health.py`:

```python
async def _probe_documents(db: AsyncSession) -> CheckResult:
    ...
    return CheckResult(STATUS_OK, "summary for the admin page", "optional detail")


CHECKS = (
    ...,
    Check("documents", "Document rendering", "delivery", "warning", _probe_documents),
)
```

Rules that keep the board honest:

- Never raise for an expected failure; return `STATUS_DOWN` with a summary a
  non-engineer can act on. A raised exception is caught and reported as down, but
  the operator loses the reason.
- Return `STATUS_SKIPPED` when the feature is not configured, so an optional
  integration never looks broken.
- Keep the probe cheap. It runs every two minutes for the life of the process.
- Prefer an authenticated, side-effect-free request. Do not create real payments,
  send real mail or charge a provider to prove it works.

The sweep serialises probes because they share one `AsyncSession`; a probe that
needs a long call should still respect `HEALTH_CHECK_TIMEOUT_SECONDS`.

## Caveats

- `storefront` and `pos_web` request the public hosts from *inside* the API
  container. If DNS or hairpin NAT blocks that from the Docker network, they read
  `down` even though users can reach the site. Point `STOREFRONT_URL` /
  `FRONTEND_URL` at an address the container can actually resolve, or treat these
  two checks as advisory.
- The KHQR failure window is in-memory and per process. A restart forgets it; the
  active provider and link checks still cover the platform after a restart.
- The sweep runs in-process, so nothing is probed while the API is not running.
  Combine it with an external uptime monitor on `/api/v1/health` if the API itself
  going down must page.
