# Adaptation Guide — deploying Prentiq to a real printing company

Prentiq is a **reference product**: the demo proves the machinery; a real
deployment replaces demo configuration with the client's operating model.
This guide classifies every adaptation as **Configuration** (UI/data),
**Extension** (small code on defined seams), **Integration** (external
systems) or **New feature** (scope decision).

## The adaptation sequence

1. **Collect the client workflow** — run the
   [CLIENT_DISCOVERY.md](CLIENT_DISCOVERY.md) package first. Do not
   configure before discovery.
2. **Product families** *(Configuration)* — create their real families
   (Catalogue, Box, Label…): page/cover flags, defaults, bleed, quantity
   defaults, artwork-gate policy.
3. **Materials** *(Configuration/Import)* — import papers/boards/films as
   products with printing metadata (one product per parent sheet size;
   GSM, coating, estimating rate). Odoo's native CSV/XLSX import works on
   all printing models; start from the material list view → Import.
4. **Machines** *(Configuration)* — work centers with hourly cost and
   press constraints (sheet min/max, colour units, perfecting).
5. **Process → resource mappings** *(Configuration)* — their process
   catalog and, per process, every internal/vendor execution candidate
   with typed constraints.
6. **Rate cards** *(Configuration)* — setup cost/time, run-rate basis and
   value, speeds, minimum charges, waste assumptions per resource;
   margin/overhead defaults per company; cost-basis policy.
7. **Estimation rules** *(Extension where needed)* — the reference
   engine covers imposition, waste, plates/clicks, linear rates and
   minimum charges. Client-specific logic (signature planning, ganging,
   price grids, energy surcharges…) extends the engine pipeline
   (`printing_estimation/engine/`) behind its typed inputs — see
   [ESTIMATION_ENGINE.md](ESTIMATION_ENGINE.md) for the seams.
8. **Finished-product identity** *(Extension, one method)* — override
   `printing.spec.get_or_create_finished_product()` to use catalog
   products, repeat-job products or another convention.
9. **Margin/approval policies** *(Configuration + light extension)* —
   defaults are per-company settings; approval thresholds (e.g. manager
   approval under X% margin) are a small guard on
   `printing.estimate.action_approve`.
10. **Validate historical quotes** *(Calibration)* — reproduce 10–20 real
    historical quotes as golden tests before go-live
    ([ESTIMATION_ENGINE.md](ESTIMATION_ENGINE.md) §Golden tests).
11. **Production workflow** *(Configuration)* — work-center calendars,
    scrap reason tags, artwork gate per family; decide subcontracting
    pattern (job-linked service POs are the reference; native
    `mrp_subcontracting` is available for resupply-style flows).
12. **Accounting / e-invoice** *(Configuration + compliance workstream)* —
    `l10n_vn` is a TT200-based technical starting point; statutory
    compliance and the e-invoice provider are accountant-led decisions
    (see [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md)).
13. **Migrate master/open data** *(Import)* — customers, vendors, open
    orders; use Odoo import + `scripts/` patterns.
14. **Train users** — estimator, production, manager role walk-throughs
    (roles in [SECURITY.md](../SECURITY.md)).
15. **Parallel-run** — estimate real jobs in both systems; compare via
    the estimate breakdown report until tolerances hold.
16. **Cutover** — freeze legacy quoting, go live, keep the legacy system
    read-only.

## Extension points (stable seams)

| Seam | Mechanism |
|---|---|
| Finished-product identity | override one method on `printing.spec` |
| Engine policies | subclass/extend `engine/pipeline.py` steps (pure functions, typed inputs) |
| Material rate resolution | override `printing.estimate._resolve_material_rate` |
| Route candidates | override `printing.estimate._printing_resource_inputs` |
| Production generation | override `printing.estimate.option._generate_*` methods |
| Gates | extend `_check_artwork_gate` or add analogous guards |
| Lifecycle events | `_fire_printing_event` + Odoo automation rules ([INTEGRATIONS.md](INTEGRATIONS.md)) |

**Anti-pattern:** never key logic on record names ("if machine == 'SM74'").
Add a typed field instead.
