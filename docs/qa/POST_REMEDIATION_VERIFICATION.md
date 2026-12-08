# Post-Remediation Verification (live tenants)

Run against the merged `main` code with the local API restarted, using the
existing QA tenants. Each check was executed through the API and read back.

## Restaurant tenant

| Check | Expected | Actual | Result |
|---|---|---|---|
| Open shift, sell 3.85 cash | live sales 3.85 | 3.85 | PASS |
| Live expected drawer (float 100) | 103.85 | 103.85 | PASS |
| Close with 103.85 | difference 0.00 | 0.00 | PASS |
| Sell 1.10 then refund it fully | net-after unchanged apart from the 3.85 shift sale | 20.30 → **24.15** (+3.85), not 23.05 | PASS |
| Split cash + cash 11.00 | recorded as cash 11.00 | cash delta **11.00**, no `mixed` row | PASS |

The refund test is the BUG-001 regression in production shape: the refunded
order no longer removes its own revenue twice. Under the old clamp the same run
would have produced 23.05.

## Electronics tenant (earlier run, same code)

| Check | Expected | Actual | Result |
|---|---|---|---|
| Sell serial without its own cost after a 100 trade-in layer | 200 (product cost) | **200.00** (old sale 100.00 stays historical) | PASS |

## Shop tenant

| Check | Expected | Actual | Result |
|---|---|---|---|
| API unreachable, cash sale | queued, not failed | `chmaba.offline.orders` entry written | PASS |
| API restored, page reload | queue flushed once | **CHM-000003 paid 5.50**, one row | PASS |

## Scale

| Check | Before | After | Result |
|---|---|---|---|
| `GET /products` at 50k | 500 error | **200**, 2.1 s, 28 MB | PASS (pagination still recommended) |
| `GET /inventory` at 50k | 24.7 s | **1.64 s** | PASS |

## Guide copy

Both guide migrations are applied; the public guide API serves the corrected
copy, and `test_guide_copy_qa_fixes.py` fails if the stale phrases return.
