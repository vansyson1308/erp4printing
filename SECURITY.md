# Security Model

## Roles (reference set)

Defined in `printing_core/security/printing_security.xml` under the
"Printing" privilege:

| Group | Intended user | Rights on printing models |
|---|---|---|
| Printing User | anyone in the shop | read everything printing |
| Estimator / Sales | estimators, sales | create/edit specs, estimates, options, quotations |
| Production User | shop floor | production flows (standard MRP rights still apply) |
| Printing Manager | owner/manager | full printing configuration + delete rights |

Roles compose with standard Odoo groups (Sales, Manufacturing, Purchase,
Accounting) — assign both sides per user. `mrp.group_mrp_routings` is
required for work-order surfaces (seeded for demo users).

## v0.1 policy decisions (explicit)

- Estimators approve their own estimates (margin/approval thresholds are
  a roadmap item, added per client policy at adaptation time).
- The **artwork gate is a production decision**: only Production
  users/managers can approve or change it — enforced in code because
  upstream sale ACLs give salespeople write access to MOs of their own
  orders.
- Printing users get **read-only** visibility of jobs/work orders/BoMs/
  scrap; job-cost rollups are computed via a narrow privileged read so an
  estimator can see the summary without ACLs on every accounting record.

## Invariants enforced in code (not only UI)

- Approved/superseded estimates immutable (write guard, all users).
- Committed options one-way and immutable; exactly one per estimate
  (constraint).
- Locked specifications immutable outside controlled flows; components/
  finishing/quantities guarded too.
- Snapshot BoMs and their lines/operations write-protected outside the
  generator; archived after job completion.
- Artwork gate blocks production start until approval is recorded.
- These guards apply identically over RPC (see INTEGRATIONS.md).

## Deployment security basics

- Demo credentials (`admin`/`admin`, DB `odoo`/`odoo`) are for local demo
  only; rotate everything in `.env` for shared environments.
- Bind the app to localhost / internal networks; TLS-terminate with a
  reverse proxy; restrict the database manager (`list_db = False`).
- No secrets are committed to this repository (`.env` is gitignored;
  `.env.example` carries placeholders only).
- API access uses per-user API keys (revocable in user preferences);
  integration users should get minimal groups.
