# Changelog

## v0.2.0 — 2026-12-22

### Screens

- New Overview: late, due and waiting jobs first, then money, a job board
  sorted by due date and, on an empty system, five steps to the first job.
- Work orders, jobs, estimates and quotations are readable on a phone.
- One-page A4 job ticket with barcode, QR code and a sign-off column for each
  operation.
- The Overview no longer returns quotes and margins to users without a
  printing role; before, any signed-in user could ask for them.

### Running it

- Every pull request runs the full suite on the real runtime and photographs
  the screens of each demo persona.
- The database manager is closed and the master password has no default.
  Backup and restore scripts, a health check, and a demo reset that refuses
  a database with real users.

### Estimation

- The upgrade script of 0.2 now really runs: the addons carry version 0.2.0.
  Existing companies keep their prices (press forms are not counted until
  the setting is switched on).
- An unprinted component (0/0) is no longer charged a press setup and
  make-ready sheets when press forms are counted.
- One estimate can be sold on one order only. Reopening an old quotation or
  confirming two of them together is refused.
- The ordered quantity is compared in the unit of the product: 1,000 dozens
  no longer pass as 1,000 pieces.
- A blocked quotation can be neither signed nor paid online. A payment that
  arrives anyway stays booked, and the salesperson is told why the order is
  still open.
- Accepting an old quotation no longer fails on specification checks that
  did not exist when it was approved.
- A quotation in a currency without an exchange rate is refused instead of
  being converted 1:1.
- Salespeople without a printing role can commit a printing quotation, and
  confirming the order creates its print job.
- The portal tells the customer that a blocked quotation is being revised;
  before, the Sign, Pay and Reject buttons were just gone.

### Production and job cost

- A completed job with only a down payment or a part of it invoiced is no
  longer reported as a loss. Its margin counts once all its copies are on
  posted invoices. Partial invoices belong to the completed parts first.
- An invoice in a foreign currency that was credited in full counts as
  credited, also when the exchange rate has changed since.
- The plan of a job estimated in another currency is shown in company
  currency, at the rate of the order date, like the actual cost.
- When a partly completed order is cancelled and confirmed again, a job for
  the cancelled rest is created. Copies that production closed short on
  purpose are not made again.
- Vendor work already received or billed for a cancelled job is requested
  again, and so is what a reduced vendor order no longer covers. The open
  rest of an order is reused and names the new job.
- Estimators, salespeople and managers without manufacturing rights can open
  the print jobs. The Print Job form shows them a read-only summary: status,
  progress, due date, artwork, order and, for estimators, the job cost. They
  get no additional access rights.

### Vietnamese

- The whole product is available in Vietnamese, in the words of a print shop
  (docs/GLOSSARY_VI.md); CI refuses a text without a translation.
- Purchase orders for outsourced work are written in the vendor's language,
  and machines are named in the reader's.
- The chatter says what happened in words instead of showing the technical
  name of the event. Dates and percentages follow the language.

### Upgrading a database with several companies

Records now belong to the company they were entered in. Rate cards and
specifications that another company used in an estimate or a quotation
become shared (Company empty); the upgrade log lists them. Review that list,
and share by hand what a company will need but has never used.

## v0.1.1 RC1 — 2026-08-19

First public reference release of Prentiq, a configurable ERP/MIS for
printing operations.

### Highlights

- **Configurable printing master data** — product families, materials with
  real sheet formats, machines with physical constraints, semantic
  processes, capability/rate mappings, vendors.
- **Explainable, deterministic estimation** — imposition, spoilage,
  plates/clicks and machine time computed per candidate route, with the
  rate and its source snapshotted on every cost line; approved estimates
  are immutable.
- **Quantity options as commercial alternatives** — each quantity break
  carries its route, planned cost, price and margin; exactly one option is
  committed on order confirmation.
- **Route feasibility reasoning** — incompatible machines/vendors are
  listed per estimate with the configured limit that excluded them.
- **Customer quotation** — customer-language document and professional PDF
  (company identity, quantity options, tax integrity).
- **Print Job generation** — confirming a quotation creates the complete
  job: materials incl. spoilage, dependent operations, outsourced work
  orders, artwork approval gate; business-first job screen.
- **Production tracking** — work orders with dependencies, waste/scrap
  with reasons, outsourcing, backorders, delivery and invoicing.
- **Job Cost variance** — planned vs actual vs variance per cost category,
  margin percentages, variance assessment and largest driver; waste never
  double-counted.
- **Demo & presentation packaging** — deterministic containerized demo
  (`reset-demo`), demo health check incl. real-PDF verification, Vietnamese
  client presentation and presenter script.

### Positioning

This release is a reference product intended for client-specific
discovery, calibration and adaptation — see
[docs/ADAPTATION_GUIDE.md](docs/ADAPTATION_GUIDE.md) and
[docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).
