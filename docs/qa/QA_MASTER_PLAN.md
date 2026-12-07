# QA Master Plan — Multi-Business POS SaaS

Status: **In progress** (discovery complete, coffee vertical in execution)
Owner: QA program (agent-executed, human-authorized)
Last updated: 2026-12-07

## 1. Mission

Independently verify that every business category, feature and user journey works,
that money and stock reconcile, that reports match transactions, that onboarding
and setup guides match the real UI, and that tenants are isolated. Nothing is
marked passed without executed evidence. Unexecuted and blocked tests stay
visible and never count as passing.

## 2. Test environment (verified)

| Component | Value |
|---|---|
| Branch | `docs/qa-master-program` (off `origin/main` @ `abfb2d3e`) |
| API | `http://127.0.0.1:8001` (uvicorn, `chmabapos_api`) |
| Web POS | `http://localhost:5173` (`apps/web`, Vite) |
| Admin | `http://localhost:5174/admin/` (`apps/admin`) |
| Mail | MailHog SMTP 1025 / UI `http://localhost:8025` |
| DB | `postgresql://postgres@127.0.0.1:5432/chmaba_v1` |
| Payments | `CUTLUY_MODE=mock`, Paddle sandbox, KHQR "Simulate paid" |
| Data policy | isolated `QA *` tenants only; no real payments/notifications |

Logs: `%TEMP%\chmaba-qa\{api,web,admin,mailhog}.out.log`.
DB helper: `%TEMP%\chmaba-qa\dbq.py` (stdin SQL → rows).

**Isolation rule:** every scenario runs inside a `QA <vertical> <stamp>` company.
No existing production-like tenant is mutated.

## 3. Business categories (source of truth)

`chmabapos_api/app/verticals.py` — 6 verticals over one shared engine:

| Key | Label | Default packs | Guide path |
|---|---|---|---|
| `coffee` | Café / coffee shop | variants, modifiers, delivery | coffee-shop (12 guides) |
| `restaurant` | Restaurant / food service | variants, modifiers, tables, delivery | restaurant (8) |
| `mart` | Mart / grocery | barcode, brand, UoM, variants, batches, delivery | mart (5) |
| `electronics` | Electronics store | barcode, brand, variants, serials | electronics (4) |
| `shop` | General retail shop | barcode, variants | general-retail (4) |
| `general` | Other / general | core only | general-retail (4) |

Shared path **Every shop** (4). Total 37 public guides (`/api/v1/public/guides`).

Vertical is advisory configuration, not a hard mode: API accepts every field for
every vertical, and a store may add/remove packs (Settings → Feature packs).

## 4. Surface inventory

- API: **344 paths** (181 GET, 162 POST, 50 PATCH, 31 DELETE, 7 PUT).
- Web features (26): auth, onboarding, workspace, sales/POS, catalog, dining/floor,
  kitchen, deliveries, purchasing, suppliers, inventory, customers, reports,
  team/roles, settings, billing, receipts, display, help, support, inbox,
  marketing, media, publicOrder, guides, demo.
- Reference implementations for independent math: `apps/web/src/lib/posMath.js`,
  `money.js`, `purchaseCost.js`, `batchExpiry.js`, `dashboard.js`.
- Plan gates: `chmabapos_api/app/features.py` (20 feature keys; Free / Starter / Pro).

## 5. Execution model

For each vertical: signup → verify email → company/store → vertical selection →
plan → first sale → category-specific workflows → refund/cancel → inventory and
financial reconciliation → reports → setup-guide audit.

Evidence hierarchy:
1. UI action (real browser) for anything that is a UI journey.
2. API response captured for mutations.
3. SQL read-back for persistence, stock, money.
4. Independently calculated expected value before looking at the app result.

## 6. Release gates (per vertical)

| Gate | Requirement |
|---|---|
| Critical defects | 0 unresolved |
| Financial reconciliation | 100% of executed scenarios |
| Inventory reconciliation | 100% of executed scenarios |
| Core workflows | 100% passed |
| Security | no unresolved critical/high |
| Regression | required suite green |
| Onboarding guide | completed following instructions only |

Blocked/unexecuted ≠ passed.

## 7. Current progress

| Stage | State |
|---|---|
| Discovery | Done |
| Coffee (core selling + refund + reports) | Done except discounts/tenders/shifts |
| Restaurant (tables, kitchen, dine-in) | Core done; split/merge/delivery/QR pending |
| Mart (UoM + batches + FEFO) | Core done; barcode/expiry alerts pending |
| Electronics (serials + warranty) | Core done; trade-in/claims/grading pending |
| Shop (barcode + variants) | Core selling done; variants/barcode pending |
| General | Blocked by register rate limit (5/hour) |
| Guides audit | Not started |
| Performance / security | Not started |
| Purchasing / suppliers / valuation | Not started |

Tenants: `QA Coffee 1207`, `QA Restaurant 1207`, `QA Mart 1207`,
`QA Electronics 1207`, `QA Shop 1207` — all isolated, Starter plan, mock payment,
`auto_print_receipt=false` for automation (except coffee, used to prove BUG-003).

## 8. Session log

- 2026-12-07: stack started; discovery; coffee tenant `QA Coffee 1207`
  (`qa.coffee.1207a@example.com`) created via UI; Starter activated with
  **Simulate paid** (mock); 2 sales, 1 full refund; reports reconciled;
  defects BUG-001/002 logged.
