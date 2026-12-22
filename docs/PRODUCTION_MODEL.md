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
   confirmed immediately so materials plan. BoM, MO, purchase orders,
   sequence and warehouse all belong to the company of the sale order.
3. **Outsourced work**: one draft PO per vendor from outsource lines,
   each PO line carrying `printing_job_id` (the relational cost link),
   in the currency of the estimate and with the vendor taxes of the service.

The A-vs-B decision evidence lives in
[decisions/CP1_MRP_SPIKE_DECISION.md](decisions/CP1_MRP_SPIKE_DECISION.md).

## Snapshot integrity

- Generated BoMs and their lines/operations/by-products cannot be added to,
  changed or deleted outside the generator; changed requirements mean a new
  estimate version and a new job, never silent edits. The generator is
  recognized by an in-process object in the context
  (`mrp_bom.SNAPSHOT_GENERATOR`), which an RPC client cannot send. A copy of
  a snapshot is an ordinary, editable BoM.
- When every MO of the job's production group is done/cancelled, the
  snapshot BoM is archived — history stays browsable, the BoM cannot be
  reused as a live recipe.
- Backorders/splits propagate job code, spec, option and artwork state
  through `_get_backorder_mo_vals()` (spike runtime discovery #5);
  `sale_line_id` propagation is native. Print jobs cannot be merged (the
  merged MO would lose its job identity).
- Snapshot operations carry the minutes of the whole job, so the expected
  duration of a part is proportional to its quantity.

## Gates

- **Artwork reference gate** (v0.1 scope): `artwork_required` comes from
  the product family. Until **Approve Artwork** records who/when, no work
  order can start or finish (buttons, logged duration, drag-and-drop, RPC),
  no time can be logged, no produced quantity can be entered and the job
  cannot be completed.
  Issuing material is still possible. The approval can be withdrawn
  (`action_revoke_artwork`, production role, logged in the chatter) while
  the job has not started. Approving or withdrawing covers every part of a
  split job that has not started yet. A full artwork/proof module is a
  documented later extension, not v0.1.
- **Job identity** (job code, specification, estimate option, order line,
  artwork requirement, who approved and when) is written by the generator
  only. Other users cannot change it, over RPC either.
- Material availability, work-order dependency blocking, QC-style checks:
  standard Odoo behavior (dependencies came from the BoM operations).

## Due date

The job is due on the order's delivery date (`commitment_date`). Without
one, the order date plus the line's customer lead time is used, if a lead
time is set. Otherwise the job has no due date: Odoo's own "expected date"
would be the confirmation time and every job would be late at birth.
Changing the delivery date of a confirmed order updates its unfinished jobs.

## Cancelling the order

| Situation | Result |
|---|---|
| Job not started | Job cancelled, snapshot archived, unconfirmed vendor requests cancelled |
| Vendor order already confirmed | Job cancelled; the vendor order stays and purchasing gets an activity (its buyer, else another purchase user), because only purchasing can end that commitment |
| Job in production | Refused: production cancels or completes the job first |
| Job done | Order can be cancelled, the job is history |

Cancelling the job itself treats its vendor requests the same way. An order
set back to quotation and confirmed again gets a new job (new code and
snapshot) from the same committed option. Vendor orders of the first job that
are still standing move to the new job; only missing outsourced work is
requested again. The quantity the vendor already delivered or billed (posted
bills only) was used by the first job and is requested again too, with a note
on the new job. The rest of a partly delivered order is not.

If a part of the job was completed before, the new job covers only the
missing copies, provided a part was cancelled. Its snapshot is the full one,
scaled to the quantity like a backorder, so the set-up waste is scaled too.
The vendor request of the completed part stays. If purchasing reduced it, the
quantity it lacks is requested on a new draft order, with a note on the job.
A job that production closed short without a backorder is not topped up, also
when it replaced an earlier, cancelled job.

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
