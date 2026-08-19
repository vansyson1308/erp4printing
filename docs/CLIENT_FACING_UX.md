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
├── Job Cost                  (management money screen)
└── Configuration             (Product Setup · Production Resources)
```

## Business language layer

The **Print Job** is a primary view over the standard manufacturing
order: job code + title dominate; tabs read Materials / Operations /
Job Cost; the generated BoM appears as read-only **Production Plan**;
Unbuild is hidden in job context; "Produce All" reads **Complete
Production**. Consultants keep full depth via the **Technical** tab
(MO reference, estimate/spec/option links) and standard Manufacturing
menus — nothing is removed, only re-presented.

## Personas (demo)

Minh Nguyễn (Sales & Estimating, Vietnamese UI) · Lan Trần (Production
Manager — presenter account) · Quang Phạm (Press Operator). All demo
activity is persona-authored; OdooBot is not a factory employee.

## Dashboard truth

Every Overview figure comes from one batched server call
(`mrp.production.get_prentiq_overview_data`) over live records — covered
by `test_09_overview_kpis_match_records`. No static counts, no fake KPIs.

## Known presentation limits

- Vietnamese covers the Prentiq surfaces (≈195 strings), not every
  upstream label.
- Changing a user's language from a shell requires a server restart
  (runtime cache); the UI preference path applies immediately.
- Browser favicon remains the platform default (title is branded).
