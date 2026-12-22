# Prentiq Demo Script (10–20 minutes)

> Presenter quick reference (scene order, exact clicks, WOW moments,
> reset command, do-not-claim list):
> [DEMO_CHEATSHEET.md](DEMO_CHEATSHEET.md) — use the cheat sheet's
> 10-minute order for short meetings; the scenes below are the full
> 20-minute narrative.

Audience: printing-company owner/management. Environment: seeded demo DB
(`docker compose run --rm app reset-demo`; restart with
`docker compose up -d app`). Presenter login `lan.tran` / `prentiq` — lands
directly on the Prentiq Operations Overview. The estimator persona
`minh.nguyen` runs in Vietnamese; the Prentiq surfaces are translated.

Seeded story (An Phú Printworks, fictional): **Job A** Mekong Foods
catalogue (offset, completed, costed) · **Job B** Saigon Coffee cards
(digital, in production) · Aurora estimate awaiting approval · Delta
quote awaiting the customer. Operated by personas Minh Nguyễn (sales),
Lan Trần (production manager), Quang Phạm (operator).

---

**Scene 1 — Management overview.** Prentiq ▸ Overview: what is late, what is
due, what waits for whom, and the job board. Prentiq ▸ Job Cost: the completed catalogue with planned vs
actual margin. Message: *the ERP already runs the whole chain.*

**Scene 2 — Customer RFQ.** Prentiq ▸ RFQs / Opportunities: the Aurora
Travel opportunity. Open it → button **New Print Spec** — commercial
intake flows straight into a structured specification.

**Scene 3 — Print specification.** Prentiq ▸ Specifications ▸ the
catalogue spec: family-driven form (pages appear because the *Catalogue*
family says so), components (250gsm cover 4/4, 150gsm body 4/4),
finishing with typed scoping (laminate = cover only), quantity options,
revision + locked state. Message: *families are configuration, not code.*

**Scene 4 — Estimate.** Open the catalogue estimate: options per quantity
(2,000 / 5,000 / 10,000) on the offset route. Open an option → **Cost
Buildup**: paper sheets incl. waste, plates, press setup+run, lamination,
stitching, outsourced foil, packing, overhead — each line with rate and
rate source. Open the Aurora estimate: press **Compute Options** live.
Message: *explainable, deterministic estimating — not a black box.*

**Scene 5 — Quotation.** From the estimate: **Generate Quotation** → the
sale order; print the quotation PDF — it carries the quantity-options
table; the order line reflects the selected option. Switch the selected
option → the draft quote re-prices.

**Scene 6 — Order to manufacturing.** Confirm the quotation. Show what
appeared automatically: the job (Prentiq ▸ Jobs) with job code, locked
spec, committed option; the generated **BoM snapshot** (components incl.
spoilage allowance, operations with dependencies); for the catalogue —
the draft **outsourced foil PO**. Message: *commitment generates
production; nothing is retyped.*

*Jobs lists open on open jobs: remove the "Open" filter to find the
completed Job A, or open it from the Overview board.*

**Scene 7 — Production.** On Job B (in progress): work orders with the
dependency chain, expected durations from the estimate, material
reservation, the **artwork approval gate** (try starting Job A's clone
without approval → actionable error). Record time, register scrap with a
reason.

**Scene 8 — Outsource.** Job A → smart button **Outsourced**: vendor PO,
billed; its cost flows into the job.

**Scene 9 — Delivery & invoice.** Job A's sale order: delivery done,
customer invoice posted — standard ERP chain, VN-ready technical
localization (VietQR/e-invoice modules exist upstream; statutory
compliance is a client-side workstream — be explicit about this).

**Scene 10 — Job Cost Summary (climax).** Job A ▸ **Job Cost** tab and
the printed *Job Cost Summary*: Materials / Machine / Finishing /
Outsource / Waste / Overhead × Estimate / Actual / Variance, plus revenue
and margin — every actual figure from real documents created in scenes
6–9. Message: *you finally see per-job truth.*

**Scene 11 — Adaptability.** Prentiq ▸ Configuration: change a machine
rate → recompute the *Aurora* estimate (new numbers) → open Job A's
committed estimate (unchanged — historical snapshots are immutable). Show
Job B chose the digital route purely because the offset press cannot take
SRA3 board — constraint data, not code. Add a new finishing resource live
if asked.

Close: **“Now we map this reference model to your actual operation.”**
(→ [CLIENT_DISCOVERY.md](CLIENT_DISCOVERY.md))
