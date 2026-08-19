# CP1 MRP Materialization Spike — Decision Memo

Decides Architecture Plan v1.1 §I: how a committed printing estimate option
materializes into production. Full §J matrix executed against both candidates
on a real Odoo 19 registry. **Final run: 24/24 tests passed (12 per candidate).**

## A. Environment

| Item | Value |
|---|---|
| OS | Windows 10 Pro 10.0.19045 (dev machine) |
| Python | 3.10.6 |
| Odoo | 19.0 final, commit `446ef988` (branch `claude/printing-erp-architecture-823914`, baseline upstream `19.0`) |
| PostgreSQL | 16 (Docker `postgres:16`, container `printing-spike-pg`, bound 127.0.0.1:5432, dev-only credentials) |
| Python deps | `requirements.txt` installed except `libsass` (needs C toolchain; only used for SCSS asset builds, not server-side tests) + `lxml_html_clean` |
| Addons path | `addons,custom_addons/spikes` |
| Test command | `python odoo-bin -d spike_db --db_host=127.0.0.1 --db_port=5432 --db_user=odoo --db_password=odoo --addons-path=addons,custom_addons/spikes -u printing_mrp_spike --test-enable --test-tags=printing_spike --stop-after-init --log-level=test` |
| Final result | `0 failed, 0 error(s) of 24 tests` — 24 post-tests in 32.6s, 16,028 queries |

## B. Candidate A — BoM-less job MO

| Row | Test | Result |
|---|---|---|
| 1 | MO confirmation | **PASS** — confirms, `reservation_state` computed, no spurious procurement |
| 2 | Reservation incl. spoilage | **PASS** — 5,400 sheets (5,000 net + 400 waste) reserved |
| 3 | WO dependency sequencing | **PASS** — `blocked_by_workorder_ids` set directly on WOs; laminate `blocked` until print finishes |
| 4 | Planning | **PASS** — `button_plan` schedules BoM-less workorders, dates set |
| 5 | Scrap + reason | **PASS** — `stock.scrap` with reason tag linked via `production_id` |
| 6 | Partial + backorder refs | **PASS** — backorder found via `production_group_id.production_ids`; `sale_line_id` survives split. Wizard chain: backorder only (BoM-less MO consumption is effectively flexible — no consumption warning) |
| 7 | Valuation `_cal_price` | **PASS** — finished value = components + workcenter time (within 1%) |
| 8 | MO Overview | **PASS WITH CAVEAT** — report renders; **`bom_cost` = 10,620,000 = materials only.** With no BoM, the planned-operations component is absent from the overview's planned column; planned-vs-real for operations is not natively visible |
| 9 | Outsourced op (service PO) | **PASS** — PO→bill line joins to job (`purchase_line_id`, origin) |
| 10 | SO→delivery linkage | **PASS** — SOL `qty_delivered` = 2,000 after delivery |
| 11 | Cancellation | **PASS** — moves cancelled, no orphan analytic lines |
| 12 | Reorder | **PASS** — regeneration from the same option data reproduces the job |
| 13 | Upgrade safety | **CAVEAT** — BoM-less MOs are core-supported (`action_generate_bom` exists) but are the less-exercised path; row 8 is concrete evidence of second-class reporting support |
| 14 | Effort | MO create (Form/ORM) + WO ORM create + dependency link. `duration_expected` must be written explicitly (engine supplies it anyway). ~equal to B |

## C. Candidate B — generated job-specific BoM snapshot

| Row | Test | Result |
|---|---|---|
| 1 | MO confirmation | **PASS** — standard BoM→MO path |
| 2 | Reservation incl. spoilage | **PASS** — spoilage-inclusive line quantities honored |
| 3 | WO dependency sequencing | **PASS** — **BoM operation `blocked_by_operation_ids` materialized into real WO dependencies** at MO creation |
| 4 | Planning | **PASS** |
| 5 | Scrap + reason | **PASS** |
| 6 | Partial + backorder refs | **PASS WITH CAVEAT** — `sale_line_id` survives; chain = `['mrp.consumption.warning', 'mrp.production.backorder']`: partial consumption triggers a warning wizard (BoM consumption default). Generator must set `consumption='flexible'` (or per policy) on generated BoMs to match shop-floor expectations |
| 7 | Valuation `_cal_price` | **PASS** — identical formula/result to A |
| 8 | MO Overview | **PASS** — **`bom_cost` = 12,320,000 = materials + planned operations**; native planned-vs-real per MO complete |
| 9 | Outsourced op (service PO) | **PASS** |
| 10 | SO→delivery linkage | **PASS** |
| 11 | Cancellation | **PASS** |
| 12 | Reorder | **PASS** — plus the BoM snapshot itself is a ready-made reorder template |
| 13 | Upgrade safety | **GOOD** — exercises only the most-traveled Odoo path (BoM→MO); no reliance on BoM-less edge behavior |
| 14 | Effort | BoM create (lines + operations + deps) + standard MO create. Expected durations derive natively from `time_cycle_manual` + workcenter capacity/setup/cleanup. ~equal to A |

## D. Runtime discoveries (assumptions changed by real execution)

1. **`--test-tags` alone runs nothing**: post-install tests execute only `if config['test_enable']` (`odoo/service/server.py:1588`). `--test-enable` is mandatory.
2. **Odoo's test loader skips inherited test methods** (`odoo/tests/loader.py:29-37`, `test_case_class.__dict__`); a shared-matrix mixin requires `allow_inherited_tests_method = True` on concrete classes.
3. **`mrp.group_mrp_routings` is a hard prerequisite**: the MO form's Work Orders page is group-gated (`mrp_production_views.xml`, page `operations`). Without the group, Form-based flows break in *two* ways: A cannot author workorders at all, and B's `web_save` produced workorder create-commands missing `workcenter_id` (NOT NULL violation). Feature group must be enabled in any deployment using job workorders.
4. **Form tooling cannot author `workorder_ids` pre-save** (required `production_id` not in subview). Production generators must use ORM creation — which they would anyway.
5. **Backorder linkage confirmed at runtime**: `mrp.production.production_group_id.production_ids` (v19 replaced procurement-group-based lookup); `sale_line_id` propagates to the backorder for both candidates. Consequence: any future printing fields on `mrp.production` that must survive splits need explicit propagation in `_get_backorder_mo_vals()` (pattern: `mrp_account` propagates `extra_cost`).
6. **Consumption semantics differ by construction**: BoM-less MO ⇒ effectively flexible (no warning); generated BoM ⇒ warning wizard on deviation unless `consumption` is set at generation time.
7. **MO Overview planned column depends on the BoM**: without one, planned operation cost is absent (A: 10.62M vs B: 12.32M for the identical job).
8. Environment: Odoo 19 on Windows/Python 3.10 runs the full MRP test stack with `requirements.txt` minus `libsass`; `gevent`/`greenlet` are excluded on win32 by the requirements markers themselves.

## E. Code required per candidate (production projection)

- **A**: generator writes MO + raw moves + workorders + dependency links + explicit `duration_expected`; must re-implement planned-cost visibility (MO Overview gap) and keep every authored field split-safe itself.
- **B**: generator writes one `mrp.bom` (lines + operations + operation dependencies + `consumption` policy) and creates the MO by the standard path; Odoo derives workorders, dependencies, expected durations, planned costs. Needs: BoM snapshot immutability discipline (lock/archive after confirm) + a product to hang the BoM on (`product_tmpl_id` required — interacts with the finished-product discovery decision, Plan §L).

## F. Upgrade-risk comparison

A leans on the *permissive* behavior of MOs without BoMs — supported, but demonstrably second-class in at least one shipped report, and more likely to regress silently across 19.x updates. B consumes the primary, contract-like BoM→MO pipeline that every Odoo manufacturing customer exercises. **B is lower-risk.**

## G. Costing implications

Identical valuation on both (`_cal_price`: components + workcenter time + extra). B additionally gets complete native planned-vs-real in MO Overview. Neither changes Plan §K: authoritative planned cost remains the committed estimate option; the BoM snapshot is a *materialization artifact*, not a cost authority. The Job Cost Summary (relational joins) is unaffected by the choice.

## H. Winner

**CANDIDATE B SELECTED**

## I. Rationale

Both candidates pass all 12 runtime rows, so the decision falls to the plan's §11 preference order: B preserves the most standard Odoo behavior (rule 1), showed concrete evidence of better native support (MO Overview row 8), carries lower upgrade sensitivity (rule 7, §F), yields a self-documenting artifact — the BoM snapshot *is* the approved build recipe (rule 8) — and doubles as the reorder template (rule 5). Implementation effort is approximately equal (row 14 tie-breaker not needed). A's only structural advantages (no BoM records, no consumption-warning default) are respectively a non-factor by explicit review guidance and a one-line generator setting.

## J. Consequences for Architecture Plan v1.1 (decisions now closed)

1. §I is closed: **job materialization = generated job-specific BoM snapshot** (components + operations + operation dependencies), standard MO creation, BoM locked/archived after job confirmation.
2. §E Job Ticket entity: MO extension keeps `job_code`/spec/option refs; add: generated-BoM m2o + snapshot-immutability rule; propagate job refs in `_get_backorder_mo_vals()`.
3. Generator contract: estimation option → BoM values must set `consumption` policy explicitly ('flexible' default, pending discovery).
4. Deployment baseline must enable `mrp.group_mrp_routings`.
5. §L (finished-product identity) becomes **more** load-bearing: every job BoM needs a product template. The §L discovery questions are now the top structural unknown. **[CLIENT DISCOVERY REQUIRED]**
6. The spike module `custom_addons/spikes/printing_mrp_spike` is retained until `printing_production`'s real generator has equivalent regression coverage, then deleted per its README.

## Reproducing the environment

```bash
docker compose -f custom_addons/docker-compose.dev.yml up -d   # PostgreSQL 16 on 127.0.0.1:5432
pip install -r requirements.txt   # on Windows: libsass may fail — safe to skip for server-side work
pip install lxml_html_clean
```
