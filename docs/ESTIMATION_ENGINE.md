# Estimation Engine

Location: `custom_addons/printing_estimation/engine/` — pure Python, no
ORM, deterministic, side-effect free. The ORM layer
(`models/printing_estimate.py`) builds typed inputs from records, runs the
pipeline, and persists options/lines/traces.

## Pipeline (per quantity × candidate printing route)

```
SpecInput ──► component computation
              piece size (finished/open; cover = open or 2×finished width)
              n-up imposition (both orientations, bleed + gripper)
              net sheets (flat: qty/ups · paged: qty×pages/(ups×2))
              waste (setup sheets + run %)
              impressions (sides × passes; perfecting = 1 pass)
              plates (colours F+B, only if resource requires plates)
          ──► cost lines
              material (sheets × resolved rate, source recorded)
              prepress/plates · printing (setup + run basis, min charge)
              finishing/packing per spec order (typed apply_to scoping)
              vendor resources → outsource section
              overhead % → policy line
          ──► OptionResult: planned cost, unit cost, price (margin %),
              expected durations per operation, immutable calc trace
```

Route feasibility is decided by **typed constraints only**: sheet min/max,
colour capability, n-up ≥ 1, resource availability per process. Skipped
routes are reported with reasons on the estimate ("Routes Skipped" tab).

## Rate bases (reference set)

`per_hour` (uses `run_speed_per_hour`), `per_1000_impressions`,
`per_click`, `per_sheet`, `per_unit`; plus `setup_cost`, `setup_time_min`,
`min_charge`, `waste_setup_sheets`, `waste_run_pct` per resource.
Quantity drivers per process: `press_sheet`, `finished_unit`,
`impression`, `plate`, `fixed`.

## Cost-basis policy (materials)

Per estimate: `estimating_rate` (product's estimating rate, fallback
standard) · `standard_cost` · `supplier_rate` (first supplierinfo,
fallback standard). The resolved **rate and its source are snapshotted**
into every line — approved estimates stay reproducible after any master
data change (enforced by immutability guards + regression tests).

## Deliberate reference simplifications (extension points, not claims)

- Imposition is rectangular n-up (both orientations); no mixed
  orientation, nesting, ganging or work-and-turn optimization.
- Paged bodies use pages-per-sheet = n-up × 2; no signature planning
  (8/16-page sections, creep).
- One preferred resource per finishing process per estimate (printing
  routes multiply options; finishing does not).
- Plates are costed via a plate-basis prepress resource; plate material
  stock consumption is not generated on jobs.
- No formula DSL — client-specific rules become typed data or explicit
  pipeline extensions.

## Golden tests

Two layers (see `printing_estimation/tests/`):

1. **Reference goldens** (`test_engine.py`) — synthetic demo cases with
   hand-verified expected numbers (n-up, sheets, waste, section totals,
   determinism, min-charge floor, infeasibility reasons). These validate
   arithmetic and determinism — **they do not validate any client's
   pricing.**
2. **Client goldens (future)** — during adaptation, each historical client
   quote becomes a fixture: build the `SpecInput` + resource inputs from
   the client's data of that date, assert section totals within an agreed
   tolerance. The engine's pure-function boundary means fixtures need no
   database. Store them in the client's project addon, not in the product.
