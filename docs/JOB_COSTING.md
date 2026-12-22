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
| Waste | `scrap_ids` (done) move values, fallback qty × standard | own summary row; scrapped finished goods are not added, their cost is already in the rows above |
| Outsource | PO lines with `printing_job_id` → balance of posted vendor bills and credit notes, plus the unbilled quantity of confirmed POs at PO value (labelled approximation) | company currency |
| Revenue | `sale_line_id.invoice_lines` (posted customer invoices/refunds), plus the line's share by order value of posted down payments not deducted yet | company currency |
| Overhead | estimate's overhead % applied to actual subtotal | managerial allocation, not a journal entry |

Analytic accounting is **not required** for job margin. It can still be
layered on for cross-document reporting (native `project_mrp_account`
pattern) without changing this model.

Planned figures of an estimate in another currency are converted to the
company currency at the rate of the order date, the day the commitment was
made. A later rate does not move the plan.

A posted down payment is revenue, but no result: screens, the Overview and
the printed report show the actual margin only once the copies of the job
are on posted invoices (`job_is_invoiced`). An invoice credited in full, in
its own currency, does not count, whatever the exchange rate did since. A
credit note for some copies at the invoiced price takes these copies back; a
discount lowers the revenue, not the number of invoiced copies.
Invoiced copies also suffice when they equal what was delivered and no
delivery is open.

A credit note lowers the vendor cost and does not re-open the billed
quantity as a commitment.

## Split jobs (backorders)

A job completed in parts is several MOs with one job code. Materials, time
and waste are recorded per MO. Planned cost, planned revenue, vendor cost
and invoiced revenue exist once per job, so each MO shows its share: its
quantity divided by the quantity of all MOs of the job that are not
cancelled. List totals therefore add up to the job (within rounding).

While only a part of the job is invoiced, its revenue goes to the completed
MOs first, oldest first, each up to its own quantity. With 2,000 of 5,000
completed and invoiced, the completed MO shows 40% of the price next to 40%
of the cost, and the MO still to be made shows nothing. An MO that is
invoiced for less than its quantity shows that revenue but no margin yet.

A job that ends below the ordered quantity (rest cancelled, or closed without
a backorder) is still compared with the plan of the full order. Its variance
label names the missing copies instead of calling the lower cost favorable;
`job_short_quantity` and `job_short_note` carry the figure.

## Who can read it

Cost, revenue and margin fields carry the *Estimator / Sales* group
(Printing Managers included). Other users can open the job but not read
these values on screens, in reports, exports or over RPC.

## The Job Cost Summary

Available as a form tab on every job and as a printable QWeb report:
Materials / Printing-Machine / Finishing-Packing / Outsource / Waste /
Overhead × Estimate / Actual / Variance, plus Total Cost, Revenue and
Margin (planned and actual). All actual figures come from real posted
documents — the report contains no stored numbers of its own.

## Known interpretation notes

- Revenue means *invoiced*, down payments included, also where accounting
  books the down payment on a liability account until delivery.
- Unbuilding a finished job returns its paper to stock through moves of the
  unbuild order, which are not part of the job. The Summary keeps showing the
  material as used and the time as spent.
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
