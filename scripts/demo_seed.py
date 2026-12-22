# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Seed the Prentiq presentation company and reference story.

Run through the Odoo shell (invoked by the container's reset-demo/bootstrap-demo modes):

    python odoo-bin shell -d <db> --addons-path=addons,custom_addons \
        < scripts/demo_seed.py

Idempotent: existing demo documents (matched by spec title) are kept.

SYNTHETIC PRENTIQ REFERENCE COMPANY — everything seeded here ("An Phú
Printworks", its people, customers, rates and jobs) is fictional demo
data. Business-facing names deliberately carry no "(DEMO)" noise; this
file and the demo XML location are the internal classification.
"""
import base64
from datetime import date, timedelta

from odoo import fields
from odoo.tools import convert_file, file_path

DEMO_COMPANY = "An Phú Printworks"

DEMO_MASTER_FILES = [
    'demo/demo_partners.xml',
    'demo/demo_workcenters.xml',
    'demo/demo_processes.xml',
    'demo/demo_materials.xml',
    'demo/demo_resources.xml',
    'demo/demo_families.xml',
]

# Presentation personas (fictional; demo credentials only — never reuse).
PERSONAS = {
    'minh': {'login': 'minh.nguyen', 'name': 'Minh Nguyễn',
             'function': 'Sales & Estimating'},
    'lan': {'login': 'lan.tran', 'name': 'Lan Trần',
            'function': 'Production Manager'},
    'quang': {'login': 'quang.pham', 'name': 'Quang Phạm',
              'function': 'Press Operator'},
}
DEMO_PASSWORD = 'prentiq'


def _ref(name):
    return env.ref(f'printing_core.{name}')


def _log(message):
    print(f"[demo_seed] {message}")


def _load_prentiq_terms():
    env['ir.module.module']._load_module_terms(
        ['printing_core', 'printing_estimation', 'printing_production'],
        ['vi_VN'], overwrite=True)


def _ensure_company():
    company = env.company
    if company.name != DEMO_COMPANY:
        company.name = DEMO_COMPANY
    try:
        logo_path = file_path(
            'printing_core/static/description/anphu_logo.png')
        with open(logo_path, 'rb') as handle:
            company.logo = base64.b64encode(handle.read())
    except (FileNotFoundError, ValueError):
        _log("WARNING: company logo asset not found")
    vnd = env.ref('base.VND')
    if not vnd.active:
        vnd.active = True
    if company.currency_id != vnd:
        try:
            company.currency_id = vnd
            company.country_id = env.ref('base.vn')
        except Exception as error:  # noqa: BLE001
            _log(f"WARNING: could not switch currency to VND ({error}); "
                 "reset the demo database for a clean VND state")
    # New companies count plates and make-ready per press form. The published
    # demo figures (docs/DEMO_10_MINUTES_VI.md, presentation/) were made with
    # the v0.1 arithmetic, so the demo company keeps it. Switch it on in
    # Settings > Printing to show the difference on the catalogue: 5,000
    # copies go from 46,155,690 to 48,531,960 planned cost.
    company.printing_count_forms = False
    for pricelist in env['product.pricelist'].sudo().search(
            [('currency_id', '!=', vnd.id)]):
        pricelist.currency_id = vnd
    # Rates are converted from their own currency. Master data installed
    # before the switch above holds VND numbers under the former currency.
    env['printing.process.resource'].search(
        [('currency_id', '!=', vnd.id)]).currency_id = vnd
    # Customer documents use the standard boxed layout (logo + address).
    layout = env.ref('web.external_layout_boxed', raise_if_not_found=False)
    if layout:
        company.external_report_layout_id = layout.id
    # Synthetic company identity for customer-facing documents.
    company.write({
        'street': '128 Đường Nguyễn Văn Trỗi',
        'city': 'Thành phố Hồ Chí Minh',
        'phone': '+84 28 5555 0128',
        'email': 'sales@anphuprintworks.example.com',
        'website': 'https://anphuprintworks.example.com',
    })
    # Vietnamese for the WHOLE stack (portal, sale, account …) so customer
    # pages are single-language; Prentiq terms loaded last with overwrite.
    lang = env['res.lang']._activate_lang('vi_VN')
    installer = env['base.language.install'].create({
        'overwrite': False, 'lang_ids': [(6, 0, [lang.id])]})
    installer.lang_install()
    _load_prentiq_terms()
    # Coherent demo VAT: tax name, RATE and the customer-facing TAX GROUP
    # label (which is what quotation/invoice totals display) must agree.
    # Both company default taxes move to 10% and share a 'VAT 10%' group.
    # MUST run after lang_install(): the names are TRANSLATED fields and
    # installing a language loads its stock l10n names (e.g. 'Thuế 15%'),
    # which would silently undo an earlier rename in that language.
    sale_tax = company.account_sale_tax_id
    purchase_tax = company.account_purchase_tax_id
    taxes = (sale_tax | purchase_tax).filtered(lambda t: t)
    if taxes:
        lang_codes = [code for code, _n in env['res.lang'].get_installed()]
        for record in list(taxes) + [taxes[0].tax_group_id]:
            if not record:
                continue
            for code in lang_codes:
                record.with_context(lang=code).name = 'VAT 10%'
        for tax in taxes:
            if tax.amount != 10:
                tax.amount = 10
    # Anonymous/tokenized customer portal pages render with the PUBLIC
    # user's language — Vietnamese for this reference deployment.
    public_user = env.ref('base.public_user', raise_if_not_found=False)
    if public_user:
        public_user.sudo().lang = 'vi_VN'
    _log(f"company = {company.name} (VND, full vi_VN loaded)")


def _ensure_personas():
    users = env['res.users']
    overview = env.ref('printing_production.action_prentiq_overview')
    group_sets = {
        'minh': ['printing_core.group_printing_estimator',
                 'sales_team.group_sale_salesman', 'base.group_user'],
        'lan': ['printing_core.group_printing_manager',
                'sales_team.group_sale_salesman_all_leads',
                'mrp.group_mrp_manager', 'mrp.group_mrp_routings',
                'stock.group_stock_user', 'purchase.group_purchase_user',
                'account.group_account_invoice', 'base.group_user'],
        'quang': ['printing_core.group_printing_production',
                  'mrp.group_mrp_user', 'mrp.group_mrp_routings',
                  'stock.group_stock_user', 'base.group_user'],
    }
    personas = {}
    for key, spec in PERSONAS.items():
        groups = [env.ref(g) for g in group_sets[key]]
        user = users.search([('login', '=', spec['login'])], limit=1)
        if not user:
            user = users.create({
                'name': spec['name'],
                'login': spec['login'],
                'password': DEMO_PASSWORD,
                'function': spec['function'],
                'group_ids': [(6, 0, [g.id for g in groups])],
            })
        else:
            for group in groups:
                user.group_ids |= group
        user.action_id = overview.id
        if key == 'minh':
            # Bilingual team: the estimator works in Vietnamese.
            user.lang = 'vi_VN'
        personas[key] = user
    admin = users.search([('login', '=', 'admin')], limit=1)
    if admin:
        admin.action_id = overview.id
        admin.group_ids |= (env.ref('mrp.group_mrp_routings')
                            | env.ref('printing_core.group_printing_manager'))
    _log("personas ready: " + ", ".join(
        PERSONAS[k]['name'] for k in PERSONAS))
    return personas


def _load_reference_master_data():
    if env.ref('printing_core.demo_paper_c150_65x92',
               raise_if_not_found=False):
        _log("reference master data already present")
        return
    for filename in DEMO_MASTER_FILES:
        convert_file(env, 'printing_core', filename, {},
                     mode='init', noupdate=True)
    # The papers, processes and families that were just created have
    # Vietnamese names too; customers read them on their quotation.
    _load_prentiq_terms()
    # Vietnamese customers and vendors: portal pages, PDFs and purchase
    # orders render in their language.
    for xmlid in ('demo_customer_mekong_foods', 'demo_customer_aurora_travel',
                  'demo_customer_saigon_coffee', 'demo_vendor_foil_finishing',
                  'demo_vendor_paper'):
        _ref(xmlid).lang = 'vi_VN'
    _log("reference master data loaded (synthetic reference values)")


def _ensure_stock():
    location = env['stock.warehouse'].search(
        [('company_id', '=', env.company.id)], limit=1).lot_stock_id
    quantities = {
        'demo_paper_c150_65x92': 30000,
        'demo_paper_c250_65x92': 8000,
        'demo_paper_offset80_79x109': 20000,
        'demo_board_300_sra3': 5000,
        'demo_digital_sra3_200': 5000,
        'demo_plate_b1': 200,
        'demo_lam_film_matte': 20000,
    }
    for xmlid, qty in quantities.items():
        product = _ref(xmlid)
        available = env['stock.quant']._get_available_quantity(
            product, location)
        if available < qty:
            env['stock.quant']._update_available_quantity(
                product, location, qty - available)
    _log("material stock ensured")


def _spec_exists(title):
    return env['printing.spec'].search([('title', '=', title)], limit=1)


def _make_spec(user, title, partner, family, vals, components, finishing,
               quantities):
    return env['printing.spec'].with_user(user).create({
        'title': title,
        'partner_id': partner.id,
        'family_id': family.id,
        **vals,
        'component_ids': [(0, 0, c) for c in components],
        'finishing_ids': [(0, 0, f) for f in finishing],
        'quantity_ids': [(0, 0, {'quantity': q}) for q in quantities],
    })


def _estimate(user, spec, select_qty):
    estimate = env['printing.estimate'].with_user(user).create(
        {'spec_id': spec.id})
    estimate.with_user(user).action_compute()
    estimate.with_user(user).action_approve()
    option = estimate.option_ids.filtered(
        lambda o: o.quantity == select_qty).sorted('price_total')[:1]
    option.with_user(user).action_select()
    estimate.with_user(user).action_generate_quotation()
    return estimate


def _job_of(estimate):
    return env['mrp.production'].search([
        ('printing_estimate_option_id', '=',
         estimate.committed_option_id.id)], limit=1)


def seed_job_a(personas):
    """Completed offset catalogue — full history and cost variance story."""
    title = "Mekong Foods Spring Catalogue"
    if _spec_exists(title):
        _log("Job A already seeded")
        return
    minh, lan, quang = (personas['minh'], personas['lan'], personas['quang'])
    spec = _make_spec(
        minh, title, _ref('demo_customer_mekong_foods'),
        _ref('family_catalogue'),
        {'finished_width_mm': 210, 'finished_height_mm': 297, 'pages': 32},
        components=[
            {'role': 'cover', 'material_id': _ref('demo_paper_c250_65x92').id,
             'colours_front': 4, 'colours_back': 4},
            {'role': 'body', 'material_id': _ref('demo_paper_c150_65x92').id,
             'colours_front': 4, 'colours_back': 4},
        ],
        finishing=[
            {'process_id': _ref('process_cut').id, 'sequence': 20},
            {'process_id': _ref('process_fold').id, 'sequence': 30,
             'apply_to': 'body_only'},
            {'process_id': _ref('process_laminate').id, 'sequence': 25,
             'apply_to': 'cover_only'},
            {'process_id': _ref('process_foil').id, 'sequence': 35,
             'apply_to': 'cover_only'},
            {'process_id': _ref('process_saddle_stitch').id, 'sequence': 40},
            {'process_id': _ref('process_pack').id, 'sequence': 90},
        ],
        quantities=[2000, 5000, 10000],
    )
    estimate = _estimate(minh, spec, select_qty=5000)
    order = estimate.sale_order_id
    order.with_user(minh).action_confirm()
    job = _job_of(estimate)
    job.sudo().write({'user_id': lan.id,
                      'date_deadline': fields.Datetime.now()
                      - timedelta(days=2)})
    job.with_user(lan).action_approve_artwork()
    job.with_user(lan).action_assign()
    for po in job.outsource_po_line_ids.order_id:
        po.with_user(lan).button_confirm()
        po.with_user(lan).action_create_invoice()
        for bill in po.invoice_ids:
            bill.with_user(lan).invoice_date = date.today()
            bill.with_user(lan).action_post()
    for workorder in job.workorder_ids:
        workorder.with_user(quang).duration = \
            workorder.duration_expected * 1.1
    scrap = env['stock.scrap'].with_user(quang).create({
        'product_id': _ref('demo_paper_c150_65x92').id,
        'scrap_qty': 120,
        'product_uom_id': _ref('demo_paper_c150_65x92').uom_id.id,
        'production_id': job.id,
    })
    scrap.with_user(quang).action_validate()
    job_lan = job.with_user(lan)
    job_lan.qty_producing = job.product_qty
    job.move_raw_ids.with_user(lan).picked = True
    job_lan.button_mark_done()
    delivery = order.picking_ids.filtered(
        lambda p: p.picking_type_code == 'outgoing').with_user(lan)
    delivery.action_assign()
    delivery.move_ids.picked = True
    delivery.button_validate()
    invoice = order.with_user(lan)._create_invoices()
    invoice.with_user(lan).action_post()
    job.message_post(
        body="Job delivered complete and invoiced. Cost review available "
             "in the Job Cost tab.", author_id=lan.partner_id.id)
    _log(f"Job A complete: {job.job_code} margin planned "
         f"{job.planned_margin:,.0f} actual {job.actual_margin:,.0f}")


def seed_job_b(personas):
    """Active digital short-run job — route chosen by machine constraints."""
    title = "Saigon Coffee Barista Cards"
    if _spec_exists(title):
        _log("Job B already seeded")
        return
    minh, lan, quang = (personas['minh'], personas['lan'], personas['quang'])
    spec = _make_spec(
        minh, title, _ref('demo_customer_saigon_coffee'),
        _ref('family_business_card'),
        {'finished_width_mm': 90, 'finished_height_mm': 54},
        components=[
            {'role': 'body', 'material_id': _ref('demo_board_300_sra3').id,
             'colours_front': 4, 'colours_back': 4},
        ],
        finishing=[
            {'process_id': _ref('process_cut').id, 'sequence': 20},
            {'process_id': _ref('process_pack').id, 'sequence': 90},
        ],
        quantities=[200, 500, 1000],
    )
    estimate = _estimate(minh, spec, select_qty=500)
    order = estimate.sale_order_id
    order.with_user(minh).action_confirm()
    job = _job_of(estimate)
    job.sudo().write({'user_id': lan.id,
                      'date_deadline': fields.Datetime.now()
                      + timedelta(days=3)})
    job.with_user(lan).action_assign()
    first = job.workorder_ids.sorted('id')[:1]
    if first:
        first.with_user(quang).button_start()
    _log(f"Job B in production: {job.job_code} route "
         f"{estimate.committed_option_id.route_name}")


def seed_pipeline(personas):
    """Aurora: estimate awaiting approval · Delta: quote with customer."""
    minh = personas['minh']
    if not _spec_exists("Aurora Travel City Guide Flyer"):
        lead = env['crm.lead'].with_user(minh).create({
            'name': "Aurora Travel — city guide flyers",
            'partner_id': _ref('demo_customer_aurora_travel').id,
            'type': 'opportunity',
            'expected_revenue': 30000000,
        })
        spec = _make_spec(
            minh, "Aurora Travel City Guide Flyer",
            _ref('demo_customer_aurora_travel'), _ref('family_flyer'),
            {'finished_width_mm': 148, 'finished_height_mm': 210,
             'lead_id': lead.id},
            components=[{'role': 'body',
                         'material_id': _ref('demo_paper_c150_65x92').id,
                         'colours_front': 4, 'colours_back': 4}],
            finishing=[{'process_id': _ref('process_cut').id, 'sequence': 20},
                       {'process_id': _ref('process_pack').id,
                        'sequence': 90}],
            quantities=[5000, 10000, 20000])
        estimate = env['printing.estimate'].with_user(minh).create(
            {'spec_id': spec.id})
        estimate.with_user(minh).action_compute()
        _log("pipeline: Aurora estimate computed, awaiting approval")
    if not _spec_exists("Delta Logistics Service Brochure"):
        delta = env['res.partner'].search(
            [('name', '=', 'Delta Logistics JSC')], limit=1)
        if not delta:
            delta = env['res.partner'].create({
                'name': 'Delta Logistics JSC', 'is_company': True,
                'city': 'Hai Phong', 'lang': 'vi_VN',
                'email': 'admin@deltalogistics.example.com'})
        spec = _make_spec(
            minh, "Delta Logistics Service Brochure", delta,
            _ref('family_flyer'),
            {'finished_width_mm': 210, 'finished_height_mm': 297},
            components=[{'role': 'body',
                         'material_id': _ref('demo_paper_c150_65x92').id,
                         'colours_front': 4, 'colours_back': 4}],
            finishing=[{'process_id': _ref('process_cut').id, 'sequence': 20},
                       {'process_id': _ref('process_fold').id,
                        'sequence': 30},
                       {'process_id': _ref('process_pack').id,
                        'sequence': 90}],
            quantities=[3000, 6000])
        estimate = _estimate(minh, spec, select_qty=3000)
        order = estimate.sale_order_id
        order.with_user(minh).write({'state': 'sent'})
        _log("pipeline: Delta quote sent, awaiting customer decision")


_ensure_company()
personas = _ensure_personas()
_load_reference_master_data()
_ensure_stock()
seed_job_a(personas)
seed_job_b(personas)
seed_pipeline(personas)
env.cr.commit()
_log("demo seed finished OK")
