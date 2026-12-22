# Prentiq Demo Cheat Sheet (one page)

**URL:** http://127.0.0.1:8069
**Runtime:** the demo MUST run through Docker (`docker compose up -d`) —
it is the only runtime with wkhtmltopdf, so Print produces real PDFs.
Never present from a host `python odoo-bin` process (HTML-fallback PDFs).
**Pre-demo check:** `bash scripts/demo_healthcheck.sh` (HTTP + wkhtmltopdf
+ a real quotation PDF; refuses to pass on the wrong runtime).
**Presenter login:** `lan.tran` / `prentiq` (Lan Trần, Production Manager —
lands directly on the Prentiq Overview; no Apps/Settings noise).
Other personas: `minh.nguyen` / `prentiq` (estimator, Vietnamese UI),
`quang.pham` / `prentiq` (operator). `admin` / `admin` for implementation
only. **All demo credentials — never production.**
**Emergency reset (≈3 min, deterministic — JOB/26/0001 & JOB/26/0002
return every time):**
`docker compose stop app && docker compose run --rm app reset-demo && docker compose up -d app`
**Language:** avatar ▸ My Profile ▸ Tiếng Việt (Minh is already Vietnamese).

Seeded story (An Phú Printworks): **Job A** Mekong Foods catalogue
(completed, costed, outsourced foil) · **Job B** Saigon Coffee cards
(digital, in production, due in 3 days) · **Aurora** estimate awaiting
approval · **Delta** quote with the customer.

## 10-minute executive demo

1. **Login → Overview** *(already there)* — production tiles, sales and
   money tiles, Attention list, pipeline, job board. One line: *“this is the whole business on one
   screen — live numbers, not a mockup.”*
2. **Sales ▸ Estimates ▸ Aurora** — press **Compute Options** live.
   **WOW 1:** the options list shows quantity, route, price, **Markup (%)**
   (on cost) and **Margin on Price (%)** with a **Selected** badge; open an option → *Cost Buildup*
   (sheets incl. waste, plates, press setup/run, rate + source per line).
   Show **Excluded Routes**: one card per machine, in plain language with
   the machine's configured limits (“the 650 × 920 mm sheet is outside
   this machine's configured sheet-size range — supported up to
   330 × 488 mm”), affected quantities grouped on one line.
3. **Sales ▸ Estimates ▸ Mekong** → smart button **Quotation** → print
   the PDF: An Phú letterhead, spec summary on the order line, quantity
   options table with “Đã chọn” badge, **VAT 10% consistent from line to
   total**, zero internal jargon. The Delta customer portal shows the
   same document in the customer's language (Vietnamese).
4. **Overview ▸ job card JOB/26/0001 — Mekong Foods Spring Catalogue**
   (Production ▸ Jobs shows open jobs until you remove the filter) —
   the job's business identity leads everywhere (title, breadcrumb,
   status badge “Completed”). **WOW 2:** the commitment generated
   everything: materials (with spoilage), dependent operations,
   outsourced foil PO, artwork approval trail by Lan Trần.
5. **Job Cost tab** — **WOW 3:** ten-second read at the top: revenue,
   planned vs actual cost, **“Favorable — 14.1% under plan”**, largest
   variance driver — then the planned/actual/variance comparison table
   per cost category. Explain the variance in one line (below).
6. **Configuration ▸ Production Resources ▸ Capabilities & Rate Cards** —
   **WOW 4:** open the offset capability: *“your machines, constraints and
   rates are data — implementation is configuration, not development.”*

## 20-minute operational demo — add:

- Specification form for the catalogue (family-driven fields, cover/body
  components, finishing scoped “cover only”).
- Job B: digital route chosen purely by machine constraints; a running
  work order with dependency blocking; register scrap with a reason.
- Delivery + posted invoice from the sale order (smart buttons on the job).
- Adaptability+integrity finale: change the laminator rate → recompute
  Aurora (new numbers) → reopen approved Mekong estimate (unchanged).

## Explaining Job A's variance (one line)

“Favorable — 14.1% under plan”: materials landed exactly on estimate;
the largest driver (shown on the tab) is machine/finishing time coming
in under the rate-card (plates quoted per-plate vs real CTP minutes;
setup and minimum charges are conservative) — the estimate carries
deliberate buffers and the comparison table shows them per category,
per job. Waste is shown separately and never double-counted.

## Do NOT claim

- Vietnamese statutory/accounting compliance or e-invoice certification.
- That demo rates are market rates (all values are synthetic reference
  data — the company, people and customers are fictional).
- Client formulas — calibration happens with their historical quotes.

If anything breaks: reset (above) or use `docs/presentation/screenshots/`.
