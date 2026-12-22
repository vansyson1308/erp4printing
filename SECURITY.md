# Security Model

## Roles (reference set)

Defined in `printing_core/security/printing_security.xml` under the
"Printing" privilege:

| Group | Intended user | Rights on printing models |
|---|---|---|
| Printing User | anyone in the shop | read specifications, jobs, work orders and configuration; no estimates, no job costs |
| Estimator / Sales | estimators, sales | create/edit specs, estimates, options, quotations |
| Production User | shop floor | production flows (standard MRP rights still apply) |
| Printing Manager | owner/manager | full printing configuration + delete rights |

Roles compose with standard Odoo groups (Sales, Manufacturing, Purchase,
Accounting) — assign both sides per user. `mrp.group_mrp_routings` is
required for work-order surfaces (seeded for demo users).

## Who sees costs and prices

| Data | Readable by |
|---|---|
| Estimates, options, cost lines (cost, markup, price) | Estimator / Sales, Printing Manager |
| Planned and actual cost, revenue and margin of a job | Estimator / Sales, Printing Manager |
| Sales and money part of the Overview | Estimator / Sales, Printing Manager; quotations also need Sales rights |
| Rate cards of machines and vendors | every Printing User can read them, only managers have the menu |

- Estimates are closed to operators by access rights, not only by hidden
  menus: a read over RPC, an export or a report is refused as well. Producing,
  splitting, completing and cancelling a job never needs them.
- Integration users that read estimates or job costs need *Estimator / Sales*.
- The quotation PDF shows quantities and selling prices to whoever may read
  the order.
- Work-center hourly costs, product costs and purchase prices follow the
  standard Manufacturing, Inventory and Purchase rights.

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
- The state of an estimate or specification moves only through its methods
  (`action_compute`, `action_approve`, `action_new_version`, ...), which carry
  the checks. Writing `state` directly is refused for every user, over RPC and
  import too.
- Options computed from a specification or policy that has changed since
  cannot be approved, quoted or ordered.
- Committed options one-way and immutable; exactly one per estimate
  (constraint).
- Locked specifications immutable outside controlled flows; components/
  finishing/quantities guarded too.
- Snapshot BoMs and their lines/operations write-protected outside the
  generator; archived after job completion.
- Artwork gate blocks production start until approval is recorded.
- These guards apply identically over RPC (see [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md)).

## Deployment security basics

- Demo credentials (`admin`/`admin`, DB `odoo`/`odoo`) are for local demo
  only; rotate everything in `.env` for shared environments. The demo modes
  refuse to touch a database whose name does not contain `demo`.
- Bind the app to localhost / internal networks; TLS-terminate with a
  reverse proxy.
- The container serves only `ODOO_DB` and switches the database manager off
  (`/web/database/*` and its RPC twin). The master password is never the
  runtime's default: it comes from `MASTER_PASSWORD`, or is random.
- Passwords reach the processes through the environment, not the command
  line. Whoever may run `docker` on the host can still read them.
- Backups contain all customer data. `scripts/backup.sh` makes them readable
  for their owner only; encrypt copies that leave the building.
- No secrets are committed to this repository (`.env` is gitignored;
  `.env.example` carries placeholders only).
- API access uses per-user API keys (revocable in user preferences);
  integration users should get minimal groups.
