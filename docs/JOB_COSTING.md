# Job Costing

Prentiq keeps four cost layers deliberately distinct and never claims they
are identical:

| Layer | Definition | Source of truth |
|---|---|---|
| **Planned** | what we committed to commercially | committed `printing.estimate.option` (immutable snapshot) |
| **Operational actual** | costs traceable to the job | documents relationally owned by the MO (below) |
| **Managerial** | actuals + policy allocations | Job Cost Summary (computed; stores nothing) |
| **Accounting valuation** | inventory/WIP book values | native `stock_account` / `mrp_account` (untouched) |

## Relational actuals — the MO is the join key

| Component | Join | Notes |
|---|---|---|
| Materials | `move_raw_ids` → `stock.move.value` (done moves) | Odoo 19 move-level valuation |
| Machine / finishing time | `workorder_ids.time_ids` minutes × work-center `costs_hour` | split machine-vs-finishing by the operation's semantic `printing_process_id` category — no name matching |
| Waste | `scrap_ids` (done) move values, fallback qty × standard | own summary row |
| Outsource | PO lines with `printing_job_id` → posted vendor-bill lines; confirmed-unbilled POs counted at PO value (labelled approximation) | |
| Revenue | `sale_line_id.invoice_lines` (posted customer invoices/refunds) | |
| Overhead | estimate's overhead % applied to actual subtotal | managerial allocation, not a journal entry |

Analytic accounting is **not required** for job margin. It can still be
layered on for cross-document reporting (native `project_mrp_account`
pattern) without changing this model.

## The Job Cost Summary

Available as a form tab on every job and as a printable QWeb report:
Materials / Printing-Machine / Finishing-Packing / Outsource / Waste /
Overhead × Estimate / Actual / Variance, plus Total Cost, Revenue and
Margin (planned and actual). All actual figures come from real posted
documents — the report contains no stored numbers of its own.

## Known interpretation notes

- Work-order actual cost uses the work center's `costs_hour` — align that
  configuration with the estimating rate card during adaptation, or accept
  that the two express different views (estimating rates vs internal cost
  rates). Both are visible; neither is silently rewritten.
- Before an MO completes, raw-move analytic-style values may be estimates;
  the Summary is authoritative once the job is done and billed.
- Accounting valuation of finished goods (components + work-center time +
  extra cost via `_cal_price`, labour GL at completion) serves the balance
  sheet and will legitimately differ from managerial job margin (overhead
  policy, unbilled approximations).
