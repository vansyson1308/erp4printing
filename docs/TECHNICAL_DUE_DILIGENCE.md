# Prentiq — Technical Due-Diligence Brief

For technically sophisticated client reviewers. Ten minutes of reading.

**Foundation.** Upstream Odoo 19.0 Community (LGPL-3), vendored intact at
the repo root. **Zero upstream Python/JS modifications** — verifiable:
`git diff 446ef988 -- odoo addons` is empty. All product code is three
addons under `custom_addons/` using standard extension mechanisms.

**Module boundaries.** `printing_core` (master data + specification
domain) ← `printing_estimation` (pure-python deterministic engine,
estimate/options/versioning, quotation bridge) ← `printing_production`
(job generation over standard MRP, gates, job costing). ~3,400 lines of
product Python + views/tests.

**Production design (evidence-based).** Committed estimate options
materialize as generated job-specific BoM snapshots feeding the standard
Manufacturing Order pipeline — selected over BoM-less MOs by a 24/24-green
runtime spike against both candidates
(`custom_addons/docs/CP1_MRP_SPIKE_DECISION.md`), retained as a
regression suite.

**Determinism & immutability.** The estimator is a side-effect-free
Python package (golden unit tests, no DB needed). Approved estimates,
committed options, their cost lines, locked specifications and generated
BoM snapshots are write-guarded at the ORM layer — enforced identically
over RPC, and adversarially re-tested (write/unlink/create attacks,
rate-card mutation, resource archiving; see
`docs/audit/FINAL_ACCEPTANCE_FINDINGS.md`).

**Job costing.** Relational-first: the MO owns its actuals (valued raw
moves, work-order minutes × work-center rates split by semantic process,
scrap, job-linked vendor bills, posted-invoice revenue in company
currency). Managerial overhead is a labelled policy allocation; native
accounting valuation is untouched and deliberately distinct. Demo Job A
reconciles to the đồng (`docs/audit/JOB_COST_RECONCILIATION.md`).

**Test strategy.** 27 product tests (engine goldens, lifecycle,
integration incl. backorder propagation and gate authorization) + 24
spike regression tests + headless UI smoke (every action, all four QWeb
reports) + real-Chromium E2E with screenshot evidence and zero console
errors — all executed from fresh databases.

**Deployment.** Docker image built from this source tree (no upstream
image drift), compose stack with healthchecks and named volumes,
one-command demo bootstrap, deterministic reset, executed backup/restore
drill (`docs/DEPLOYMENT.md`).

**Adaptation strategy.** Capability is code; company policy is data.
Machines, processes, rates, families, routes are configuration (proven at
runtime: a new process/resource/family produced correct new estimates
with zero code). Documented extension seams: finished-product identity
service, engine pipeline policies, material-rate resolution, generation
hooks, lifecycle events (`docs/ADAPTATION_GUIDE.md`).

**Licensing.** Upstream LICENSE/COPYRIGHT preserved; custom addons
LGPL-3; `THIRD_PARTY_NOTICES.md`. "Prentiq" is provisional pending
trademark clearance.

**Honest boundaries.** Reference estimating policies (no client
calibration yet), artwork/QC as gates not modules, no APS, Vietnamese
statutory compliance is an accountant-led implementation workstream —
`docs/KNOWN_LIMITATIONS.md` is the complete list.
