# Production Model

## Candidate-B materialization (spike-validated)

On sale-order confirmation, each line with a committed estimate option
generates (see `printing_production/models/printing_estimate_option.py`):

1. **Job BoM snapshot** (`mrp.bom`): components from material lines
   (spoilage included), operations from work-center lines (name, work
   center, `time_cycle_manual` = engine expected minutes, semantic
   `printing_process_id`), linear dependency chain, `consumption =
   'flexible'`, flagged `is_printing_snapshot`.
2. **Manufacturing Order** by the standard BoM path: job code
   (`JOB/yyyy/nnnn`), locked spec + committed option references,
   `sale_line_id` (native SO↔MO link), family-driven artwork requirement;
   confirmed immediately so materials plan.
3. **Outsourced work**: one draft PO per vendor from outsource lines,
   each PO line carrying `printing_job_id` (the relational cost link).

The A-vs-B decision evidence lives in
[../custom_addons/docs/CP1_MRP_SPIKE_DECISION.md](../custom_addons/docs/CP1_MRP_SPIKE_DECISION.md).

## Snapshot integrity

- Generated BoMs and their lines/operations are write-protected outside
  the generator context; changed requirements mean a new estimate version
  and a new job, never silent edits.
- When every MO of the job's production group is done/cancelled, the
  snapshot BoM is archived — history stays browsable, the BoM cannot be
  reused as a live recipe.
- Backorders/splits propagate job code, spec, option and artwork state
  through `_get_backorder_mo_vals()` (spike runtime discovery #5);
  `sale_line_id` propagation is native.

## Gates

- **Artwork reference gate** (v0.1 scope): `artwork_required` comes from
  the product family; `action_start` and workorder `button_start` raise an
  actionable error until **Approve Artwork** records who/when. A full
  artwork/proof module is a documented later extension, not v0.1.
- Material availability, work-order dependency blocking, QC-style checks:
  standard Odoo behavior (dependencies came from the BoM operations).

## Shop-floor reality (Community edition)

Work orders run through the standard MRP views (list/kanban/calendar on
Printing ▸ Production). The Enterprise tablet "Shop Floor" app is not part
of Community; a dedicated kanban UX is a Phase-2 candidate
([ROADMAP.md](ROADMAP.md)). `mrp.group_mrp_routings` is enabled by the
demo seed and is a deployment prerequisite for work-order UX.

## Waste

Planned waste lives in the estimate (setup sheets + run %); actual waste
is `stock.scrap` with reason tags, linked to the job/work order and shown
as its own Job Cost Summary row.
