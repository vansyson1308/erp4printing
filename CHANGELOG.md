# Changelog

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
