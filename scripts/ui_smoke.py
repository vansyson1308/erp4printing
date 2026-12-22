# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Headless UI smoke test.

Exercises exactly what the web client requests for every Printing surface:
menu actions -> get_views -> search_read with list fields, plus QWeb PDF
report rendering (HTML pass). Run via:

    python odoo-bin shell -d <db> --addons-path=addons,custom_addons \
        --no-http < scripts/ui_smoke.py

Exits with status 1 when any check fails, so CI and the demo reset stop.
"""
import sys

failures = []


def check(label, fn):
    try:
        fn()
        print(f"[ui_smoke] OK   {label}")
    except Exception as error:  # noqa: BLE001 - report and continue
        failures.append((label, error))
        print(f"[ui_smoke] FAIL {label}: {error}")


ACTIONS = [
    'printing_core.action_printing_spec',
    'printing_core.action_printing_process',
    'printing_core.action_printing_process_resource',
    'printing_core.action_printing_product_family',
    'printing_core.action_printing_materials',
    'printing_core.action_printing_workcenters',
    'printing_core.action_printing_vendors',
    'printing_estimation.action_printing_rfqs',
    'printing_estimation.action_printing_estimate',
    'printing_production.action_printing_jobs',
    'printing_production.action_printing_workorders',
    'printing_production.action_printing_job_cost',
    'printing_production.action_printing_overview',
]


def check_action(xmlid):
    action = env.ref(xmlid)
    model = env[action.res_model]
    views = [(False, view_type.strip())
             for view_type in action.view_mode.split(',')]
    result = model.get_views(views, {'action_id': action.id,
                                     'load_filters': True})
    list_arch = result['views'].get('list') or result['views'].get('kanban')
    assert list_arch, f"no list/kanban arch for {xmlid}"
    domain = action.domain and eval(action.domain) or []  # noqa: S307
    model.web_search_read(
        domain, specification={'display_name': {}}, limit=5)


for action_xmlid in ACTIONS:
    check(f"action {action_xmlid}",
          lambda xmlid=action_xmlid: check_action(xmlid))


def check_menus():
    menus = env['ir.ui.menu'].load_menus(False)
    root_ids = [menu_id for menu_id, menu in menus.items()
                if isinstance(menu_id, int)
                and menu.get('name') == 'Prentiq']
    assert root_ids, "Printing root menu not visible"


check("menu tree contains Printing app", check_menus)


def check_overview():
    data = env['mrp.production'].get_prentiq_overview_data()
    assert data, "overview returned no data"


check("Overview dashboard data", check_overview)


def check_report(report_xmlid, records):
    report = env.ref(report_xmlid)
    html = report._render_qweb_html(report.report_name, records.ids)[0]
    assert html and b'page' in html, "empty report output"


job = env['mrp.production'].search(
    [('is_printing_job', '=', True), ('state', '=', 'done')], limit=1)
if not job:
    job = env['mrp.production'].search(
        [('is_printing_job', '=', True)], limit=1)
estimate = env['printing.estimate'].search(
    [('state', 'in', ('computed', 'approved'))], limit=1)
order = env['sale.order'].search(
    [('order_line.printing_estimate_id', '!=', False)], limit=1)

if job:
    check("report Job Ticket",
          lambda: check_report('printing_production.action_report_job_ticket', job))
    check("report Job Cost Summary",
          lambda: check_report('printing_production.action_report_job_cost', job))
if estimate:
    check("report Estimate Breakdown",
          lambda: check_report('printing_estimation.action_report_printing_estimate',
                               estimate))
if order:
    check("report Quotation (with options table)",
          lambda: check_report('sale.action_report_saleorder', order))


def check_job_cost_numbers():
    done_job = env['mrp.production'].search(
        [('is_printing_job', '=', True), ('state', '=', 'done')], limit=1)
    assert done_job, "no completed demo job"
    rows = done_job.get_job_cost_rows()
    assert len(rows) == 6
    assert done_job.planned_total_cost > 0
    assert done_job.actual_total_cost > 0
    assert done_job.actual_revenue > 0


check("job cost summary numbers", check_job_cost_numbers)

print(f"[ui_smoke] {'PASSED' if not failures else 'FAILED'} — "
      f"{len(failures)} failure(s)")
if failures:
    sys.exit(1)
