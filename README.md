# Prentiq

**A configurable ERP/MIS for printing operations — from quotation to real
job profit.**

Prentiq runs the full commercial and production lifecycle of a printing
business in one system:

```
RFQ → Specification → Explainable Estimate → Quotation
    → Print Job → Production → Delivery / Invoice
    → Planned vs Actual Job Cost
```

One source of truth from sales to the shop floor to management finance —
no more stitching Excel sheets together to know where a job, or the whole
plant, actually stands.

![Prentiq Operations Overview](docs/screenshots/overview.png)

## What is Prentiq?

Prentiq is a working printing ERP/MIS **reference product**, designed to be
adapted to a specific printer's:

- machines and their real constraints (sheet sizes, colours, speeds);
- materials and paper formats;
- processes and finishing routes;
- estimating policies, waste assumptions and rate cards;
- suppliers and outsourced operations;
- margin and approval policies;
- production workflow.

The product philosophy: **capability is engine code, company policy is
configuration.** Two different printing companies configure different
operating models without forking the product.

## What already works end-to-end

- **Operations Overview** — open quotes, jobs in production, late jobs,
  margins, waste cost and an "attention needed" list on one screen.
- **RFQ and structured specifications** — product families, components,
  materials, colours, finishing, revision locking.
- **Deterministic, explainable estimating** — imposition, spoilage,
  plates/clicks, machine time, rate + source per cost line.
- **Quantity options** — each quantity break is a real commercial
  alternative with route, cost, price and margin.
- **Route feasibility reasoning** — every incompatible machine/vendor is
  listed with the concrete configured limit that excluded it.
- **Quotation** — customer-language document with quantity options and a
  professional PDF.
- **Automatic production jobs** — confirming a quotation generates the
  complete print job: materials with spoilage, dependent operations,
  outsourced work, artwork approval gate.
- **Production tracking** — materials, work orders, waste/scrap with
  reasons, outsourcing, delivery and invoicing.
- **Planned vs actual job costing** — the financial climax: what did the
  job really earn, and which cost category drove the variance.

## Two capabilities worth a closer look

### Explainable estimation

Prentiq evaluates every configured production route and keeps the logic
behind each option — and explains **why a route is not feasible**, quoting
the machine's actual configured limits. Machine constraints are data, not
hard-coded logic.

![Estimate options with margin](docs/screenshots/estimate-options.png)

![Excluded route reasoning](docs/screenshots/excluded-routes.png)

### Actual job economics

After production, Prentiq compares **planned cost vs actual cost vs margin
variance** per cost category — materials, machine time, finishing,
outsourcing, waste (never double-counted) and overhead policy.

![Print job](docs/screenshots/print-job.png)

![Job cost — planned vs actual](docs/screenshots/job-cost.png)

The customer sees none of the internals — only a clean quotation:

![Customer quotation PDF](docs/screenshots/customer-quotation-pdf.png)

## Quick start (local demo)

Prerequisites: Docker with Compose v2.

```bash
git clone https://github.com/vansyson1308/erp4printing.git
cd erp4printing

cp .env.example .env

docker compose build
docker compose up -d db
docker compose run --rm app reset-demo
docker compose up -d app

bash scripts/demo_healthcheck.sh   # HTTP + PDF engine + real quotation PDF
```

Then open **http://127.0.0.1:8069**.

**LOCAL DEMO ONLY credentials** (fictional personas, deterministic
synthetic data — never production defaults):

| Login | Password | Role |
|---|---|---|
| `lan.tran` | `prentiq` | Production manager / presenter — lands on the Overview |
| `minh.nguyen` | `prentiq` | Estimator (Vietnamese UI) |
| `quang.pham` | `prentiq` | Operator |

The demo database resets deterministically:

```bash
docker compose stop app
docker compose run --rm app reset-demo
docker compose up -d app
```

Production deployments must change every credential and follow
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) and [SECURITY.md](SECURITY.md).

## Documentation

| Topic | Where |
|---|---|
| Product architecture | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) |
| Installation | [docs/INSTALLATION.md](docs/INSTALLATION.md) |
| Demo walkthrough | [docs/DEMO.md](docs/DEMO.md) · [docs/DEMO_10_MINUTES_VI.md](docs/DEMO_10_MINUTES_VI.md) |
| Adapting Prentiq to a printer | [docs/ADAPTATION_GUIDE.md](docs/ADAPTATION_GUIDE.md) |
| Client discovery package | [docs/CLIENT_DISCOVERY.md](docs/CLIENT_DISCOVERY.md) |
| Estimation engine | [docs/ESTIMATION_ENGINE.md](docs/ESTIMATION_ENGINE.md) |
| Production model | [docs/PRODUCTION_MODEL.md](docs/PRODUCTION_MODEL.md) |
| Job costing | [docs/JOB_COSTING.md](docs/JOB_COSTING.md) |
| Integrations | [docs/INTEGRATIONS.md](docs/INTEGRATIONS.md) |
| Quality & verification | [docs/QUALITY.md](docs/QUALITY.md) |
| Known limitations | [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) |
| Roadmap | [docs/ROADMAP.md](docs/ROADMAP.md) |

## Product presentation

A ready-to-send 10-minute client introduction (Vietnamese):

- [presentation/Prentiq_Gioi_Thieu_10_Phut_VI.pdf](presentation/Prentiq_Gioi_Thieu_10_Phut_VI.pdf)
- Presenter script: [presentation/Prentiq_10_Minute_Story_VI.md](presentation/Prentiq_10_Minute_Story_VI.md)
- Demo navigation guide: [docs/DEMO_10_MINUTES_VI.md](docs/DEMO_10_MINUTES_VI.md)

## Technical foundation

Prentiq is a product layer of three addons (`printing_core`,
`printing_estimation`, `printing_production`) on top of an open-source ERP
runtime (Odoo Community 19.0), which provides commodity ERP: CRM, sales,
inventory, purchasing, manufacturing execution, invoicing. The runtime is
**not committed to this repository** — the Docker build fetches the exact
commit pinned in [runtime.lock](runtime.lock), so the same Prentiq commit
always produces the same application. Upstream code is never modified.
See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for third-party
components and licenses.

All demonstration data — company, people, customers, rates — is synthetic.
Estimating rules ship as reference policies and are calibrated against a
real printer's historical quotes during adaptation
([docs/ADAPTATION_GUIDE.md](docs/ADAPTATION_GUIDE.md)).

## License

The Prentiq addons are licensed under LGPL-3 — see [LICENSE](LICENSE).
Third-party components are documented in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
