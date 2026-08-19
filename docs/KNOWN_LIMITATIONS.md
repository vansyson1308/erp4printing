# Known Limitations — Prentiq v0.1

Transparency list. None of these are hidden behind demo polish.

## Calibration & data

- **All demo rates, costs, spoilage values, margins and vendors are
  synthetic reference data** — they demonstrate the machinery and are not
  industry standards, not Vietnamese market rates, and not client data.
- **No client historical calibration has happened yet.** The estimator's
  reference policies (imposition, waste, plates/clicks, linear rates,
  minimum charges) are correct implementations of a reference model, not
  of any real company's pricing. Client golden tests come with discovery.

## Estimation engine (reference simplifications)

- Rectangular n-up imposition only — no ganging, nesting, mixed
  orientation, work-and-turn optimization, or signature planning/creep.
- One preferred resource per finishing process per estimate; only
  printing routes multiply options.
- Plate cost is rate-based; plate stock consumption is not generated.
- Delivery cost has a section but no carrier-rate reference
  implementation.

## Production & quality

- Artwork is a **reference gate** (approve/block + audit fields), not an
  artwork/proof/versioning module.
- No dedicated QC module — scrap-with-reason and the gate pattern are the
  v0.1 quality surface; advanced QC is a documented extension.
- No finite-capacity scheduling/APS; planning is standard Odoo. No
  Enterprise shop-floor tablet app (Community base).
- Large-format roll inventory is not modelled.

## Finance / Vietnam

- The upstream `l10n_vn` localization is **TT200-oriented and is a
  technical starting point only**; Vietnamese statutory accounting
  compliance (including the successor circular regime effective from
  FY2026) requires accountant-led validation and possible remediation at
  client-implementation time. **The demo invoice flow is a technical
  workflow demonstration, not a legal certification.**
- E-invoice provider integration is discovery-driven (upstream ships a
  Viettel SInvoice module; other providers mean integration work).
- Community edition has no dynamic Balance Sheet/P&L UI; statutory
  reporting stays with the accountant's tooling until decided otherwise.

## Product scope

- No AI features, no web-to-print, no customer portal spec intake, no
  mobile app, no payroll/HR customization — all out of v0.1 by design.
- Work-order actual costing uses work-center hourly rates; aligning those
  with estimating rate cards is an adaptation-time configuration decision
  (see JOB_COSTING.md).
- Vietnamese translation covers the Prentiq surfaces (~195 strings incl.
  the Overview, job and estimator screens), not every upstream label.
- Browser favicon remains the platform default (page titles are branded
  "Prentiq"); changing a user's language from a shell needs a server
  restart (UI preference path applies immediately).
- "Prentiq" is a provisional name pending formal trademark clearance.
