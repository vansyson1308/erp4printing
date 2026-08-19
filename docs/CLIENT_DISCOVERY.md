# Client Discovery Package

Complete this before adapting Prentiq to a real company
([ADAPTATION_GUIDE.md](ADAPTATION_GUIDE.md) step 1). Items marked ★ block
estimation calibration and should be collected first.

## 1. Estimating

- ★ Current estimation spreadsheets/system — files + a walkthrough with
  the estimator.
- ★ 10–20 historical quotes **with calculation workings**; for several,
  the actual production results and costs.
- ★ Machine list with constraints (sheet min/max, colours, perfecting,
  duplex behaviour) and machine rate cards: setup cost/time, run rates
  (per hour / per 1000 / per click), minimum charges, speeds.
- ★ Spoilage rules: make-ready sheets and running-waste % per
  machine/process; who decides overs policy.
- ★ Paper/material master: papers, boards, films; parent sheet sizes
  stocked; purchase units (ream/kg/sheet) and current costs; supplier
  terms.
- ★ Outsourced operations: which processes, which vendors, rate
  structures, material supplied or not, lead times.
- Margin & approval policy: standard margins by family/customer, floors,
  who approves exceptions, quote validity, quantity-options practice.
- Imposition practice: who plans n-up/sheet choice; standard impositions;
  ganging habits.

## 2. Operations

- Product mix by family and share of revenue/volume (chooses the first
  configured families).
- Process routes per family; operation sequences and dependencies.
- Reorder/repeat share and how repeats are re-priced.
- Finished stock practice: pure make-to-order? overruns kept/sold?
  lot/batch traceability needs? (drives the finished-product identity
  strategy).
- Artwork flow today: file channels, proof format, approver, records
  kept (decides whether the reference gate is enough or a full artwork
  module is warranted).
- QC practice: checkpoints, defect/rework records, hold rules.
- Scheduling: how jobs are sequenced today; machine calendars, shifts.

## 3. Finance

- Accounting regime and who prepares statutory reports (the shipped
  localization is a TT200-based technical baseline only — an accountant
  must validate current requirements).
- Inventory valuation preference (standard/AVCO/FIFO) — an accounting
  decision, independent of quoting.
- E-invoice provider (Viettel SInvoice is supported upstream; others are
  integration work).
- Deposits/down-payments practice, payment terms, VAT specifics.
- Overhead allocation basis for managerial job costing.

## 4. IT

- Users and roles; concurrent users; shop-floor device availability.
- Language requirements (Vietnamese UI is prepared for the printing
  surfaces).
- Legacy system and data-export capability; migration scope (masters +
  open documents recommended).
- Infrastructure preference (on-prem vs cloud), backup requirements,
  uptime expectations.
- Existing integrations (website, accounting package, spreadsheets).

## Output

The discovery output feeds directly into the adaptation sequence: families
→ materials → machines → capabilities → rate cards → engine calibration →
golden-test validation → parallel-run → cutover.
