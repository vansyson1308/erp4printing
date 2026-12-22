# Integration Readiness

Prentiq ships **integration surfaces, not connectors**. Domain logic never
lives in controllers; external systems call the same application methods
the UI uses.

## Stable application operations (authenticated RPC)

All standard Odoo RPC transports work (`/jsonrpc`, `/xmlrpc`; API keys via
user settings; interactive API docs at `/doc`). The stable operations:

| Operation | Call |
|---|---|
| Create/update customer | `res.partner` create/write |
| Create RFQ | `crm.lead` create |
| Create specification draft | `printing.spec` create (components/finishing/quantities as one2many commands) |
| Compute estimate | `printing.estimate` create + `action_compute` |
| Fetch options | read `printing.estimate.option` (+ `line_ids`, `calc_trace`) |
| Select option | `printing.estimate.option.action_select` |
| Generate quotation | `printing.estimate.action_generate_quotation` |
| Confirm order (creates job) | `sale.order.action_confirm` |
| Fetch job status | read `mrp.production` (job fields, `state`, workorders) |
| Fetch job cost summary | `mrp.production.get_job_cost_rows` + cost fields |

Reading estimates, options and job costs needs the *Estimator / Sales* role;
*Printing User* is enough for specifications and job status.

Guard rails: immutability and gate rules apply to RPC exactly as to the
UI — integrations cannot mutate approved estimates or snapshots.

## External references

Key business records (`printing.spec`, `printing.estimate`, jobs via
inherited mixin fields) carry `external_system`, `external_reference`,
`sync_state`, `last_sync_at` for idempotent integration bookkeeping. No
sync engine is included by design.

## Domain events

Lifecycle hooks fire through `_fire_printing_event` (logged +
chatter-posted): `printing.spec.completed`,
`printing.estimate.approved`, `printing.quote.generated`,
`printing.quote.committed`, `printing.job.created`,
`printing.job.completed`. Two integration patterns:

1. **Odoo automation rules** (Settings ▸ Technical ▸ Automation) on the
   state fields of the same models — no code, supports outbound webhooks.
2. **Code**: override `_fire_printing_event` in a small connector addon to
   push to a queue/endpoint. An addon that fires events of its own also
   extends `_printing_event_text`, which says the event in words in the chatter.

## What is intentionally NOT included

Web-to-print portals, e-commerce sync, accounting-package bridges,
document-storage sync, e-invoice providers beyond upstream `l10n_vn`
modules. Each is an adaptation-time integration using the surfaces above.
