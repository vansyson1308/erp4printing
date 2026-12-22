# Client-Facing UX — how Prentiq presents itself

This documents the product-experience layer added on top of the audited
backend (nothing here changes engine/costing semantics).

## Identity

- App: **Prentiq** (root menu, custom press icon, browser title
  "Prentiq – <screen>" via a title-service extension in `printing_core`).
- Login: the presentation company **An Phú Printworks** (fictional
  Synthetic Prentiq Reference Company) provides the logo — no "Your logo"
  placeholder. Upstream attribution stays intact (login footer, About,
  THIRD_PARTY_NOTICES).
- The three technical addons are internal implementation units
  (`application: False`); the visible application is the Prentiq menu.

## Landing

Demo/business users carry a Home Action pointing at the **Prentiq
Operations Overview** — login lands there, never in Discuss. Configure
any user via Settings ▸ Users ▸ Home Action (`action_prentiq_overview`).

## Navigation

```
Prentiq
├── Overview                  (live operations dashboard)
├── Sales                     (RFQs · Specifications · Estimates · Quotations)
├── Production                (Jobs · Work Orders · Materials)
├── Job Cost                  (management money screen; estimators, managers)
└── Configuration             (Product Setup · Production Resources)
```

Estimates and Job Cost are closed to operators, by access rights and not only
in the menu: they show prices and margins (see
[SECURITY.md](../SECURITY.md)). Jobs, Work Orders and Estimates open filtered on what is open now;
remove the filter to see the rest.

People without manufacturing rights (sales, estimating, management) get a
read-only summary wherever the Print Job form opens. It needs no rights on
work centers, transfers or lots.

## Business language layer

The **Print Job** is a primary view over the standard manufacturing
order: job code + title dominate; tabs read Materials / Operations /
Job Cost; the generated BoM appears as read-only **Production Plan**;
Unbuild is hidden in job context; "Produce All" reads **Complete
Production**. Consultants keep full depth via the **Technical** tab
(MO reference, estimate/spec/option links) and standard Manufacturing
menus — nothing is removed, only re-presented.

**Markup and margin are two figures.** *Markup (%)* is what the estimator
enters: price = cost × (1 + markup). *Margin on Price (%)* is what is left of
the selling price, the same figure as the planned margin of the job. The
setting is *Default Markup (%)*.

**One highlighted step per state.** An estimate suggests Compute Options, then
Approve, then Generate Quotation, then Open Quotation. When its specification
or policies change after the calculation, a warning says so, Approve and
Generate Quotation disappear, and the suggested step is Recompute (New Version
once approved). On a job it is Approve Artwork, then Complete Production;
*Withdraw Approval* takes the approval back until production starts.

A specification is found by code, title or customer wherever one is chosen,
and is shown as "code — title".

## Personas (demo)

Minh Nguyễn (Sales & Estimating, Vietnamese UI) · Lan Trần (Production
Manager — presenter account) · Quang Phạm (Press Operator). All demo
activity is persona-authored; OdooBot is not a factory employee.

## Overview: what is late, what is due, what waits for whom

| Block | Shows | Who |
|---|---|---|
| Production tiles | late, due in 7 days, waiting for artwork, active (of which running) | everybody |
| Sales and money tiles | open quotes, estimates to approve, orders in hand, actual margin and waste this month against last month | estimators, managers |
| Attention needed | the same exceptions by name, grouped by who has to act; three names per group, then "Show N more" | production groups for everybody; quotes, estimates, invoicing and overspend for estimators and managers |
| Job board | the ten jobs due first, then recently completed ones, with the current operation | everybody; margin for estimators and managers |
| Set-up checklist | five steps with their state, until the first job exists | estimators, managers |

Rules the figures follow:

- One server call (`mrp.production.get_prentiq_overview_data`), refused to
  anyone outside the printing groups, limited to the selected companies and
  searched with the reader's own rights, so a tile always equals the list it
  opens. Covered by `printing_production/tests/test_overview.py`.
- **Margin covers jobs with a posted invoice only.** A job completed today
  and invoiced tomorrow has cost but no revenue; it is listed under
  "Completed, not invoiced", never as a loss.
- "This month" is the calendar month in the reader's time zone, by completion
  date of the job.
- An open job without a due date is neither late nor due. It gets its own
  attention group, its card and form say "No due date", and the late tile
  names the number instead of saying "all on time".
- Orders in hand counts of a split job only the part not completed yet.
- Amounts in other currencies, also of jobs of other selected companies, are
  converted to the currency of the current company.
- Numbers, amounts and dates follow the reader's language. The Vietnamese
  words are fixed in [GLOSSARY_VI.md](GLOSSARY_VI.md).
- Figures refresh with the button and by themselves every two minutes while
  the browser tab is visible, so a wall screen stays current. If the server does not answer, the page says so and
  keeps the last figures.

## Quantity options on the quotation

The PDF lists one price per quantity when the estimate has several. The row
marked "Selected" repeats the order line, with its discount or agreed price.
When the ordered quantity was changed by hand, no row is marked.

## On the shop floor

- **Phones and tablets** open cards instead of lists for specifications,
  estimates, jobs and work orders.
- **Work Orders** shows what is running, then what can start, each by due
  date, with a machine selector. Each card has the job code of the ticket
  and one large Start, or Pause and Finish. An operation that cannot start
  says what it waits for.
- **Job Ticket** (Print ▸ Job Ticket) is one A4 page for an ordinary job:
  sizes, pages, bleed, paper with good sheets and overs, finishing with
  notes, specification notes, and a sign-off row per operation. The barcode
  is the job code for a hand scanner; the QR code opens the job on a phone,
  which needs `web.base.url` to be an address the phone can reach. Without
  artwork approval the ticket prints "DO NOT PRINT".

## Accessibility

Status is always written, never colour alone; text contrast is at least
4.5:1; every tile, row and card is a button reachable by keyboard with a
visible focus; touch targets are at least 44 px on touch screens; animation
stops under "reduce motion".

## Known presentation limits

- Vietnamese covers the Prentiq surfaces (≈195 strings), not every
  upstream label.
- Changing a user's language from a shell requires a server restart
  (runtime cache); the UI preference path applies immediately.
- Browser favicon remains the platform default (title is branded).
