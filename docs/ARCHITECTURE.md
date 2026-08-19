# Prentiq Architecture

## Principles

1. **No upstream modification.** Odoo 19 Community runs unmodified; all
   product code lives in `custom_addons/` and uses standard extension
   mechanisms (`_inherit`, mixins, view inheritance, sequences, QWeb).
2. **Capability vs policy.** Product code implements printing capability;
   everything company-specific (machines, processes, rates, families,
   margins, routes) is configuration/master data.
3. **Single sources of truth.** Odoo owns commercial/logistics/financial
   documents. The printing layer owns specification, estimate, and job
   orchestration. Snapshots are immutable once committed.
4. **Relational-first costing.** The job (Manufacturing Order) is the join
   key for actual costs; analytic accounting is not required.

## Modules

| Module | Owns |
|---|---|
| `printing_core` | `printing.process` (semantics), `printing.process.resource` (capability + rate card), material metadata on `product.template`, press constraints on `mrp.workcenter`, `printing.product.family` (spec templates), `printing.spec` (+components/finishing/quantities) with draft→complete→locked lifecycle, security groups, Printing app root |
| `printing_estimation` | Pure-python engine (`engine/`), `printing.estimate` (versioned, immutable when approved), `printing.estimate.option` (quantity×route alternatives; exactly one committed), `printing.estimate.line` (explainable cost buildup with rate-source snapshots), CRM intake, quotation bridge, margin/overhead/cost-basis policies |
| `printing_production` | Candidate-B generator (committed option → `mrp.bom` snapshot → standard MO), Job Ticket fields + artwork gate, snapshot immutability guards, backorder propagation, job-linked purchase orders for outsourced work, Job Cost Summary (computed + QWeb), Jobs/Production/Job Cost/Overview navigation |

Dependency chain: `printing_core` ← `printing_estimation` ← `printing_production`.

## Key architectural decisions (evidence-backed)

- **Job materialization = generated job-specific BoM snapshot** (standard
  MO path). Decided by a 24/24-green runtime spike against both candidates:
  [custom_addons/docs/CP1_MRP_SPIKE_DECISION.md](../custom_addons/docs/CP1_MRP_SPIKE_DECISION.md).
  Generated BoMs use `consumption='flexible'` and operation dependencies;
  they are write-protected after generation and archived when the job
  chain completes.
- **Process ≠ resource.** A process ("Laminate") is semantic; execution
  candidates (work center A, vendor B) carry typed constraints and rates.
  The engine selects by constraint filtering — never by record names.
- **Estimates are immutable snapshots.** Approved estimates and committed
  options cannot change; rate-card changes affect only new versions.
  `sale_margin.purchase_price` is a display mirror, never authoritative.
- **Finished-product identity is a service boundary.**
  `printing.spec.get_or_create_finished_product()` (reference: one MTO
  product per spec revision) is the single override point for catalog /
  repeat-job / per-job identity policies.
- **Gates extend standard transitions.** The artwork gate blocks
  `mrp.production.action_start` / `mrp.workorder.button_start`; no
  replacement state machines.

## Data flow

```
crm.lead → printing.spec (draft→complete)
        → printing.estimate (compute → options → approve)
        → sale.order (selected option priced; options table on quote PDF)
        → confirm ⇒ option committed + spec locked
        → mrp.bom snapshot + mrp.production (job) [+ outsource POs]
        → reserve / artwork gate / work orders / scrap
        → finished goods → delivery (sale flow) → invoice
        → Job Cost Summary (planned vs actual vs variance)
```

## Cost layers (kept distinct)

| Layer | Source |
|---|---|
| Planned | committed `printing.estimate.option` snapshot |
| Operational actual | MO-linked documents (moves, WO time, scrap, bills) |
| Managerial | Job Cost Summary = actuals + overhead policy |
| Accounting valuation | native `stock_account`/`mrp_account` (untouched) |

## Upstream update strategy

Upstream base: Odoo `19.0` branch (commit `446ef988` at product start).
To update: fetch upstream 19.0, merge into the product branch (custom code
never conflicts with core by construction), reinstall requirements, run
the full product test suite plus the spike regression tags, run
`scripts/ui_smoke.py`, and only then roll out. Never cherry-pick core
edits into `odoo/` or `addons/`.
