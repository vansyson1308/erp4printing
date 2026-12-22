# Known Limitations — Prentiq v0.2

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
  orientation, work-and-turn optimization, or signature planning/creep. A
  partial last form of a book is charged as a full one.
- One resource per finishing process per option (the first that can take
  the sheet, preferred first); only printing routes multiply options.
- Companies upgraded from 0.1 keep counting one set of plates per component
  and one press setup per job, which undercosts books and catalogues (10%
  on the 2,000-copy demo catalogue). Switch on *Count Plates and Make-ready
  per Press Form* in the settings after reviewing the effect on your prices.
- A blank component (0/0) adds no setup when forms are counted, but its
  sheets are still charged as one press run, and it has to fit the press.
- Unit prices are rounded to the smallest unit of the currency (1 ₫) before
  they are multiplied; very cheap pieces such as labels feel that rounding.
- Plate cost is rate-based; plate stock consumption is not generated.
- Delivery cost has a section but no carrier-rate reference
  implementation.

## Several companies

- A specification, estimate or rate card is seen by its own company, or by
  all when Company is empty; there is no list of selected companies.
- The upgrade from 0.1 shares the rate cards and specifications that another
  company had already used (see the changelog). A shared rate card keeps the
  currency of its former owner, so a company with another currency now gets
  converted rates where 0.1 took the bare numbers.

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
- Every text of the three Prentiq addons is translated into Vietnamese (CI
  refuses a missing one); labels of the platform itself follow its own
  translation. The wording has not been read by a print shop yet.
- A vendor or customer line rewritten as "1 lot" is compared as quantity 1:
  the job then shows no margin, or the vendor work is requested again.
- Browser favicon remains the platform default (page titles are branded
  "Prentiq"); changing a user's language from a shell needs a server
  restart (UI preference path applies immediately).
- "Prentiq" is a provisional name pending formal trademark clearance.
