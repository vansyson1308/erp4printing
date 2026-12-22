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
              press forms (paged body on a press with plates, see below)
              net sheets (flat: qty/ups · paged: qty×pages/(ups×2))
              waste (setup sheets per form + run %)
              impressions (sides × passes; perfecting = 1 pass)
              plates (colours F+B per form, only if resource requires plates)
          ──► cost lines
              material (sheets × resolved rate, source recorded)
              prepress/plates · printing (setup + run basis, min charge)
              finishing/packing per spec order (typed apply_to scoping)
              vendor resources → outsource section
              overhead % → policy line
          ──► OptionResult: planned cost, unit cost, price (markup %),
              expected durations per operation, immutable calc trace
```

Route feasibility is decided by **typed constraints only**: sheet min/max,
colour capability, n-up ≥ 1, resource availability per process. Skipped
routes are reported with reasons on the estimate ("Excluded Routes" tab).

Sheet limits are orientation-free: a 650×920 sheet runs on a press whose
card says 1020×720. The declared orientation is used when it fits; a turned
sheet is imposed turned, so the gripper margin always comes off the height
as written on the press card.

## Press forms (plates and make-ready)

A paged body is printed as several different forms. With *n* pages per
side, one sheet carries 2×n pages, so a 32-page body at 8-up is **two**
forms, and the cover is a third one. Every form needs its own plates, its
own make-ready sheets and its own press setup (`setup_cost`,
`setup_time_min`). One setup on the rate card means one form, both sides.

Policy *Count Plates and Make-ready per Press Form*
(`res.company.printing_count_forms`, copied to `count_forms` on each
estimate and into its calc trace):

- **On** — default for new companies.
- **Off** — the v0.1 arithmetic: one set of plates per component and one
  press setup per job. The upgrade to 0.2 sets existing companies and
  estimates to Off, so no price moves until somebody decides it.

A component without any colour is no form: a blank insert adds no setup and
no make-ready sheets when forms are counted. Its sheets are still charged as
one press run.

Work that is one form (flyers, cards) costs the same either way. The demo
catalogue (32 pages A4 + cover, 4/4, 650×920) shows the gap:

| Copies | Planned cost, Off | On | Undercounted |
|---:|---:|---:|---:|
| 2,000 | 21,307,806 | 23,684,076 | 10.0% |
| 5,000 | 46,155,690 | 48,531,960 | 4.9% |
| 10,000 | 87,568,830 | 89,945,100 | 2.6% |

The missing 2.4 million is a fixed cost (8 plates, 150 sheets, 2 setups
and their share of the overhead), so short runs suffer most. The demo seed
keeps the policy Off to reproduce the published demo figures.

**Partial last form.** 36 pages at 16 pages per form are three forms. The
last one has a full set of plates and a full make-ready, and its pages are
repeated on the sheet as many whole times as they fit (4 pages: 4 copies
per sheet). Places that cannot be filled stay blank: 28 pages need as many
sheets as 32. This is the careful reference choice; a shop that would run
the rest as work-and-turn, or split it into smaller sections, needs fewer
plates or sheets.

**Plateless presses.** A digital press prints the pages of a book one after
the other from one file; a new "form" costs neither plates nor make-ready.
Routes without `requires_plates` therefore keep one setup per job, waste
per component and area-based sheets under both policies.

## Finishing resources

Each operation offers its resources of the estimate's company, preferred
first. For work done on press sheets (`press_sheet`, `impression`) the
engine takes the first one whose sheet limits accept every sheet it has to
process. A preferred machine that was passed over is listed under Excluded
Routes with its replacement; when none can take the sheet the route is
excluded. The sheet is assumed to arrive uncut: enter the limits of a
folder fed with pre-cut sections accordingly, or leave them empty.

`cover_only` / `body_only` scope every quantity basis. An operation whose
component is not printed costs nothing, and the specification check refuses
a cover-only operation without a cover.

## Rate bases (reference set)

`per_hour` (uses `run_speed_per_hour`), `per_1000_impressions`,
`per_click`, `per_sheet`, `per_unit`; plus `setup_cost`, `setup_time_min`,
`min_charge`, `waste_setup_sheets`, `waste_run_pct` per resource.
Quantity drivers per process: `press_sheet`, `finished_unit`,
`impression`, `plate`, `fixed`.

## Cost-basis policy (materials)

Per estimate: `estimating_rate` (product's estimating rate, fallback
standard) · `standard_cost` · `supplier_rate` (the vendor price Purchase
would select today: validity dates, company, minimum quantity, discount,
unit of measure; fallback standard). Vendor quantity breaks follow the
sheets the job needs, cover and body together when they share a paper. A
job below every minimum uses the price of the smallest one.

Material and resource rates in another currency are converted to the
currency of the estimate at today's rate; without any configured exchange
rate the computation stops instead of assuming 1:1. The same holds for a
quotation in another currency than its estimate. The resolved **rate and its source are snapshotted**
into every line — approved estimates stay reproducible after any master
data change (enforced by immutability guards + regression tests).

## Price: markup, not margin

`price = cost × (1 + markup)`. The field is `margin_pct` for historical
reasons and is labelled *Markup (%)*. Each option also shows
`margin_on_price_pct`, the share of the price that is margin — the figure
the job cost screen uses. A 30% markup is a 23.1% margin on the price.

## Outdated options

Computing stores a fingerprint of what the specification and the policies
asked for (geometry, pages, components, finishing, quantities, currency,
cost basis, markup, overhead, form policy). When they change afterwards,
`is_outdated` is set and approval, quotation and order confirmation stop
with an instruction. While a quotation cannot be confirmed, the customer
can neither sign nor pay it on the portal. Rates, machine limits and paper sizes are not part of
it: an approved price does not follow master data. Estimates computed
before 0.2 have no fingerprint and are never flagged.

## Explanations and languages

The engine emits messages as code + parameters (`engine/messages.py`) and
stays free of ORM and language. The models render them for the reader:
`description`, `uom_display` and `rate_source_display` on cost lines, the
excluded-route cards on the estimate. A cost line names everything its
amount holds beyond quantity × rate: the setup, and the minimum charge when
it applied. The English text is stored next to it (`name`, `reason`) and is
the fallback for rows created before 0.2.

To add a sentence, add a template wrapped in `_lt()` to `TEMPLATES`; the
translation export collects it.

## Deliberate reference simplifications (extension points, not claims)

- Imposition is rectangular n-up (both orientations); no mixed
  orientation, nesting, ganging or work-and-turn optimization.
- Paged bodies use pages-per-sheet = n-up × 2; no signature planning
  (mixed 8/16-page sections, work-and-turn for a partial form, creep).
- One resource per finishing process per option (printing routes multiply
  options; finishing does not).
- Plates are costed via a plate-basis prepress resource; plate material
  stock consumption is not generated on jobs.
- No formula DSL — client-specific rules become typed data or explicit
  pipeline extensions.

## Golden tests

Two layers (see `printing_estimation/tests/`):

1. **Reference goldens** (`test_engine.py`, `test_engine_forms.py`) — synthetic demo cases with
   hand-verified expected numbers (n-up, sheets, waste, section totals,
   determinism, min-charge floor, infeasibility reasons). These validate
   arithmetic and determinism — **they do not validate any client's
   pricing.**
2. **Client goldens (future)** — during adaptation, each historical client
   quote becomes a fixture: build the `SpecInput` + resource inputs from
   the client's data of that date, assert section totals within an agreed
   tolerance. The engine's pure-function boundary means fixtures need no
   database. Store them in the client's project addon, not in the product.
