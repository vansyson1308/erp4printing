# Quality & Verification

How Prentiq v0.1.1 RC1 was verified. All checks below run against the
containerized reference deployment built from this repository at the
runtime commit pinned in [`runtime.lock`](../runtime.lock).

## Automated test suite — 30 tests, all green

Run it yourself from a clean checkout:

```bash
docker compose run --rm app test
```

| Area | Coverage |
|---|---|
| **Deterministic estimator** (11 tests) | Golden-value cost buildup (imposition, spoilage, plates, machine time), route candidate generation, quantity options, rate-source snapshotting, humanized route-exclusion reasons, determinism (same spec → same numbers). |
| **Estimation lifecycle** (10 tests) | Estimate versioning, immutability of approved estimates/options over RPC, quotation generation, committed-option invariants, sale-line quantity lock, tax label/rate/amount consistency on customer documents, excluded-route presentation. |
| **Production integration** (9 tests) | Candidate-B contract: job generation from the committed option (materials incl. spoilage, dependent operations, outsourced PO), snapshot BoM immutability and archival, artwork gate authorization, backorder propagation of job identity, scrap capture, delivery/invoicing linkage, Job Cost reconciliation, Overview KPI truth (every figure traced to records). |

## Continuous integration

| Workflow | When | What |
|---|---|---|
| **CI** | every pull request and `main` | syntax, XML, one version across the addons and the changelog, documentation links, a complete Vietnamese translation, engine tests without the runtime (seconds) |
| **Integration** | every pull request and `main`, except documentation-only changes | the full suite on the pinned runtime, then the demo seed and the headless UI smoke |
| **Screenshots** | pull requests that touch a screen, or by hand | the real application as each demo persona at 1440×900 and 390×844 |

Integration and Screenshots drive the application through
`docker/entrypoint.sh`, so the script a customer runs is covered as well.
The image build and the PDF engine are not: use the demo health check.

Screenshots fails on a browser console error, an error dialog, or a page
that scrolls sideways on a phone. Download the `screenshots` artifact to
review the pictures. The same check runs against a local demo:

```bash
pip install playwright && playwright install chromium
python scripts/ui_screenshots.py --out screenshots
```

## Security invariants

- Approved estimates, committed options, locked specifications and
  generated BoM snapshots are write-protected at the ORM layer (guards
  are enforced over RPC, not only in the UI) and covered by tests.
- Role model: estimator / production / manager groups with
  least-privilege access; artwork release requires a production role.
- No upstream core modifications and no monkey-patching — upgrade-safe
  extension points only.

## Fresh-install & demo determinism

- The demo bootstrap (`docker compose run --rm app reset-demo`) drops and
  rebuilds the database from source: install → seed → headless UI smoke.
  It is deterministic — the same jobs, estimates, quotes and cost figures
  return every time. Verified repeatedly from clean builds.
- All demo data (company, personas, customers, rates) is synthetic.

## Actual-cost reconciliation

The Job Cost Summary was reconciled line-by-line against its relational
sources: raw material move values, work-order minutes × work-center
rates, scrap values, posted vendor bills for outsourced operations and
posted customer invoices. Planned spoilage is part of planned quantities;
the Waste row shows additional recorded scrap only (no double counting).

## Browser end-to-end

Playwright verification against the running container as the demo
personas: business-first Print Job screen (identity, status, hidden raw
internals for operators), estimate options and excluded-route reasoning,
Overview KPIs, customer portal, and viewport checks at 1440×900 and
1366×768 (no overflow, no clipped content), with zero browser console
errors.

## Real PDF verification

`scripts/demo_healthcheck.sh` verifies on every run that the serving
runtime generates a real quotation PDF over HTTP: `Content-Type:
application/pdf`, `%PDF-` signature, rendered company header/footer
(patched-Qt wkhtmltopdf 0.12.6.1) — guarding against silent HTML
fallback.
