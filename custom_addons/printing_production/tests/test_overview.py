# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Overview dashboard, shop-floor views and printed documents: who may see
what, and whether a figure says the truth."""
import json
from datetime import timedelta

from lxml import etree, html

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools.misc import format_amount, format_date, formatLang

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestPrentiqOverview(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.partner = env['res.partner'].create({'name': 'Overview Customer'})
        cls.paper = env['product.product'].create({
            'name': 'Overview Paper 150gsm 650x920',
            'type': 'consu', 'is_storable': True,
            'is_printing_material': True, 'material_type': 'paper',
            'gsm': 150, 'sheet_width_mm': 650, 'sheet_height_mm': 920,
            'standard_price': 2000,
        })
        cls.family = env['printing.product.family'].create({
            'name': 'Overview Flyer', 'code': 'OVWFLYER',
            'default_body_material_id': cls.paper.id,
            'require_artwork_gate': True,
        })
        presses = env['mrp.workcenter'].create([
            {'name': 'Overview Press A', 'costs_hour': 400000,
             'is_printing_press': True},
            {'name': 'Overview Press B', 'costs_hour': 300000,
             'is_printing_press': True}])
        cutter = env['mrp.workcenter'].create({
            'name': 'Overview Cutter', 'costs_hour': 150000})
        cls.p_print = env['printing.process'].create({
            'name': 'Overview Offset', 'code': 'OVW_OFFSET',
            'category': 'printing', 'quantity_basis': 'impression',
            'sequence': 10})
        cls.p_cut = env['printing.process'].create({
            'name': 'Overview Cut', 'code': 'OVW_CUT',
            'category': 'finishing', 'quantity_basis': 'press_sheet',
            'sequence': 20})
        env['printing.process.resource'].create([
            {'process_id': cls.p_print.id, 'resource_type': 'workcenter',
             'workcenter_id': press.id,
             'run_rate_basis': 'per_1000_impressions',
             'run_rate_value': rate, 'run_speed_per_hour': 8000,
             'setup_time_min': 45, 'setup_cost': 350000,
             'waste_setup_sheets': 100, 'waste_run_pct': 2.0}
            for press, rate in zip(presses, (180000, 900000))
        ] + [
            {'process_id': cls.p_cut.id, 'resource_type': 'workcenter',
             'workcenter_id': cutter.id, 'run_rate_basis': 'per_sheet',
             'run_rate_value': 30, 'run_speed_per_hour': 5000,
             'setup_cost': 50000, 'is_preferred': True}])
        warehouse = env['stock.warehouse'].search(
            [('company_id', '=', env.company.id)], limit=1)
        env['stock.quant']._update_available_quantity(
            cls.paper, warehouse.lot_stock_id, 100000)

        cls.operator = new_test_user(
            env, 'ovw_operator',
            'base.group_user,printing_core.group_printing_production')
        cls.estimator = new_test_user(
            env, 'ovw_estimator',
            'base.group_user,printing_core.group_printing_estimator,'
            'sales_team.group_sale_salesman_all_leads')
        cls.manager = new_test_user(
            env, 'ovw_manager',
            'base.group_user,printing_core.group_printing_manager')

    def _quote(self, quantities=(1000,), title='Overview Flyer Job'):
        spec = self.env['printing.spec'].create({
            'partner_id': self.partner.id,
            'family_id': self.family.id,
            'title': title,
            'finished_width_mm': 148, 'finished_height_mm': 210,
            'notes': 'Pantone 186 on the logo',
            'component_ids': [Command.create({
                'role': 'body', 'material_id': self.paper.id,
                'colours_front': 4, 'colours_back': 1})],
            'finishing_ids': [Command.create({
                'process_id': self.p_cut.id, 'notes': 'Trim to 148x210'})],
            'quantity_ids': [Command.create({'quantity': quantity})
                             for quantity in quantities],
        })
        estimate = self.env['printing.estimate'].create({'spec_id': spec.id})
        estimate.action_compute()
        estimate.action_approve()
        estimate.action_generate_quotation()
        return estimate

    def _job(self, title='Overview Flyer Job', due=None):
        estimate = self._quote(title=title)
        estimate.sale_order_id.action_confirm()
        job = self.env['mrp.production'].search([
            ('printing_estimate_option_id', '=',
             estimate.committed_option_id.id)])
        self.assertEqual(len(job), 1)
        if due is not None:
            job.date_deadline = fields.Datetime.now() + due
        return job

    def _data(self, user, **context):
        return self.env['mrp.production'].with_user(user).with_context(
            **context).get_prentiq_overview_data()

    @staticmethod
    def _kpis(data):
        return {kpi['key']: kpi for kpi in data['kpis'] + data['money_kpis']}

    @staticmethod
    def _groups(data):
        return {group['key']: group for group in data['attention']}

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------

    def test_01_only_printing_users(self):
        """The method is public over RPC: a portal customer must not read
        the shop's customers, quotations and margins."""
        self._job()
        portal = new_test_user(
            self.env, 'ovw_portal', 'base.group_portal')
        internal = new_test_user(self.env, 'ovw_plain', 'base.group_user')
        for user in (portal, internal):
            with self.assertRaises(AccessError):
                self._data(user)

    def test_02_operator_sees_production_without_money(self):
        job = self._job()
        data = self._data(self.operator)
        payload = json.dumps(data, ensure_ascii=False)
        self.assertEqual(set(self._kpis(data)),
                         {'active', 'late', 'due', 'artwork'})
        self.assertFalse(data['money_kpis'])
        self.assertFalse(
            set(self._groups(data))
            - {'late', 'due', 'artwork', 'no_due_date'})
        card = next(c for c in data['jobs'] if c['id'] == job.id)
        self.assertFalse(card['result'])
        currency = self.env.company.currency_id
        for amount in (job.planned_margin, job.planned_revenue,
                       job.planned_total_cost):
            self.assertTrue(amount)
            self.assertNotIn(
                format_amount(self.env, amount, currency), payload)

    def test_03_estimator_and_manager_see_money(self):
        job = self._job()
        waiting = self._quote(title='Overview Second Quote')
        waiting.sale_order_id.action_quotation_sent()
        kpis = self._kpis(self._data(self.estimator))
        quotes = self.env['sale.order'].search_count([
            ('state', 'in', ('draft', 'sent')),
            ('order_line.printing_estimate_id', '!=', False)])
        self.assertEqual(int(kpis['quotes']['value']), quotes)
        for key in ('estimates', 'in_hand', 'margin', 'waste'):
            self.assertIn(key, kpis)

        # A manager without sales rights gets no quotation figures and no
        # tile that would open on an access error; the rest still works.
        data = self._data(self.manager)
        kpis = self._kpis(data)
        self.assertEqual(kpis['quotes']['value'], '–')
        self.assertFalse(kpis['quotes']['action'])
        card = next(c for c in data['jobs'] if c['id'] == job.id)
        self.assertIn(format_amount(
            self.env, job.planned_margin, self.env.company.currency_id),
            card['result'])

    def test_04_only_selected_companies(self):
        self._job(due=timedelta(days=-3))
        other = self.env['res.company'].create({'name': 'Overview Other'})
        self.manager.company_ids += other
        data = self._data(self.manager, allowed_company_ids=other.ids)
        kpis = self._kpis(data)
        self.assertEqual(kpis['active']['value'], '0')
        self.assertEqual(kpis['late']['value'], '0')
        self.assertFalse(data['jobs'])
        self.assertFalse(data['attention'])
        # Nothing produced yet: the first-run checklist replaces an empty
        # dashboard, for those who can act on it.
        self.assertEqual(len(data['setup']['steps']), 5)
        self.operator.company_ids += other
        self.assertFalse(self._data(
            self.operator, allowed_company_ids=other.ids)['setup'])

    # ------------------------------------------------------------------
    # Figures
    # ------------------------------------------------------------------

    def test_05_late_due_and_artwork(self):
        before = self._kpis(self._data(self.operator))
        late = self._job('Overview Late', due=timedelta(days=-3))
        self._job('Overview Soon', due=timedelta(hours=30))
        self._job('Overview Later', due=timedelta(days=5))
        self._job('Overview Far', due=timedelta(days=30))
        data = self._data(self.operator)
        after = self._kpis(data)

        def grown(key):
            return int(after[key]['value']) - int(before[key]['value'])
        self.assertEqual(grown('active'), 4)
        self.assertEqual(grown('late'), 1)
        self.assertEqual(grown('due'), 2)
        self.assertEqual(grown('artwork'), 4)
        self.assertEqual(after['late']['tone'], 'danger')
        # Late is said in words, not only by colour.
        self.assertEqual(late._job_due(), ('3 days late', 'danger'))
        # The figure and the list behind the tile agree.
        for key in ('late', 'due', 'artwork', 'active'):
            self.assertEqual(
                self.env['mrp.production'].with_user(
                    self.operator).search_count(after[key]['action']['domain']),
                int(after[key]['value']), key)
        # Next due first on the board.
        cards = [card['title'] for card in data['jobs']]
        self.assertLess(cards.index('Overview Late'),
                        cards.index('Overview Soon'))
        self.assertLess(cards.index('Overview Soon'),
                        cards.index('Overview Later'))

        late.action_approve_artwork()
        kpis = self._kpis(self._data(self.operator))
        self.assertEqual(int(kpis['artwork']['value']),
                         int(after['artwork']['value']) - 1)

    def test_06_attention_never_hides_silently(self):
        for index in range(5):
            self._job(f'Overview Late {index}', due=timedelta(days=-2))
        group = self._groups(self._data(self.operator))['late']
        count = int(group['count'])
        self.assertGreaterEqual(count, 5)
        self.assertEqual(len(group['items']), 3)
        self.assertIn(str(count - 3), group['more'])

    def test_06b_job_without_due_date_is_named(self):
        """It is neither late nor due, so no other figure would show it."""
        job = self._job('Overview Undated')
        self.assertFalse(job.date_deadline)
        self.assertEqual(job._job_due(), ('no due date', 'warning'))
        group = self._groups(self._data(self.operator))['no_due_date']
        found = self.env['mrp.production'].with_user(self.operator).search(
            group['action']['domain'])
        self.assertIn(job, found)
        self.assertEqual(int(group['count']), len(found))
        job.date_deadline = fields.Datetime.now() + timedelta(days=9)
        self.assertNotIn(job, self.env['mrp.production'].search(
            group['action']['domain']))
        # Nothing to ask for once the job is over.
        job.action_cancel()
        job.date_deadline = False
        self.assertEqual(job._job_due()[0], '')

    def test_06c_no_late_job_is_not_all_on_time(self):
        """Zero late jobs says nothing about jobs nobody dated."""
        Production = self.env['mrp.production']
        soon = fields.Datetime.now() + timedelta(days=9)
        Production.search([
            ('is_printing_job', '=', True),
            '|', ('date_deadline', '=', False),
            ('date_deadline', '<', fields.Datetime.now()),
        ]).date_deadline = soon
        job = self._job('Overview Undated Too')
        self.assertFalse(job.date_deadline)
        late = self._kpis(self._data(self.operator))['late']
        self.assertEqual(late['value'], '0')
        self.assertEqual(late['tone'], 'warning')
        self.assertEqual(late['sublabel'], '1 without a due date')
        job.date_deadline = soon
        late = self._kpis(self._data(self.operator))['late']
        self.assertEqual(late['tone'], 'success')
        self.assertEqual(late['sublabel'], 'all on time')
        job.date_deadline = fields.Datetime.now() - timedelta(days=1)
        late = self._kpis(self._data(self.operator))['late']
        self.assertEqual(late['tone'], 'danger')

    def test_07_uninvoiced_job_is_not_a_loss(self):
        job = self._job()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = job.product_qty
        job.move_raw_ids.picked = True
        job.button_mark_done()
        self.assertEqual(job.state, 'done')
        self.assertLess(job.actual_margin, 0, "cost booked, no revenue yet")

        Production = self.env['mrp.production']
        self.assertEqual(Production._overview_month_result(job)['margin'], 0)
        data = self._data(self.manager)
        self.assertIn('to_invoice', self._groups(data))
        card = next(c for c in data['jobs'] if c['id'] == job.id)
        self.assertEqual(card['result'], 'not fully invoiced yet')
        self.assertFalse(card['result_tone'])

        waiting = int(self._groups(data)['to_invoice']['count'])
        invoice = job.sale_line_id.order_id._create_invoices()
        invoice.action_post()
        self.assertTrue(job.actual_revenue)
        result = Production._overview_month_result(job)
        self.assertEqual(result['invoiced'], 1)
        self.assertAlmostEqual(result['margin'], job.actual_margin)
        data = self._data(self.manager)
        group = self._groups(data).get('to_invoice')
        self.assertEqual(int(group['count']) if group else 0, waiting - 1)
        card = next(c for c in data['jobs'] if c['id'] == job.id)
        self.assertEqual(
            card['result_tone'],
            'success' if job.actual_margin >= 0 else 'danger')
        self.assertIn(format_amount(
            self.env, abs(job.actual_margin), self.env.company.currency_id),
            card['result'])

    def test_07b_down_payment_does_not_make_a_loss(self):
        """A deposit below the cost, and the final invoice still to come."""
        job = self._job()
        order = job.sale_line_id.order_id
        self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=order.ids).create({
                'advance_payment_method': 'percentage', 'amount': 10.0,
            }).create_invoices()
        order.invoice_ids.action_post()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = job.product_qty
        job.move_raw_ids.picked = True
        job.button_mark_done()
        self.assertEqual(job.state, 'done')
        self.assertGreater(job.actual_revenue, 0)
        self.assertLess(job.actual_margin, 0)

        Production = self.env['mrp.production']
        result = Production._overview_month_result(job)
        self.assertEqual((result['invoiced'], result['margin']), (0, 0))
        data = self._data(self.manager)
        card = next(c for c in data['jobs'] if c['id'] == job.id)
        self.assertEqual(card['result'], 'not fully invoiced yet')
        self.assertFalse(card.get('result_tone'))
        groups = self._groups(data)
        self.assertIn(job, Production.search(
            groups['to_invoice']['action']['domain']))
        if 'review' in groups:
            self.assertNotIn(job, Production.search(
                groups['review']['action']['domain']))

        order._create_invoices(final=True).action_post()
        result = Production._overview_month_result(job)
        self.assertEqual(result['invoiced'], 1)
        self.assertAlmostEqual(result['margin'], job.actual_margin)

    def test_08_foreign_currency_is_converted(self):
        """A quotation in dollars must not be added to dong as is."""
        foreign = self.env['res.currency'].create({
            'name': 'OVW', 'symbol': 'O', 'rounding': 0.01,
            'rate_ids': [Command.create({
                'name': fields.Date.today() - timedelta(days=1),
                'rate': 2.0, 'company_id': self.env.company.id})]})
        self.assertAlmostEqual(
            self.env['mrp.production']._overview_company_amount([
                (foreign, 100.0), (self.env.company.currency_id, 7.0)]),
            57.0)

    def test_09_numbers_follow_the_user_language(self):
        lang = self.env['res.lang']._activate_lang('vi_VN')
        job = self._job(due=timedelta(days=10))
        job_vi = job.with_context(lang=lang.code)
        self.assertEqual(
            job_vi._format_number(12500),
            formatLang(job_vi.env, 12500, digits=0))
        self.assertIn(
            format_date(job_vi.env, job.date_deadline, date_format='dd/MM'),
            job_vi._job_due()[0])
        self.assertEqual(job_vi.job_quantity_display,
                         formatLang(job_vi.env, job.product_qty, digits=0))
        self.assertEqual(job._format_size(148, 210), '148 × 210 mm')
        self.assertEqual(job._format_size(720, 1020), '720 × 1020 mm')
        self.assertEqual(job._format_size(148.5, 210), '148.5 × 210 mm')

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    def test_10_views_load_for_their_users(self):
        actions = {
            'printing_core.action_printing_spec': self.operator,
            'printing_core.action_printing_materials': self.operator,
            'printing_estimation.action_printing_estimate': self.estimator,
            'printing_production.action_printing_jobs': self.operator,
            'printing_production.action_printing_overview': self.operator,
            'printing_production.action_printing_workorders': self.operator,
            'printing_production.action_printing_job_cost': self.estimator,
        }
        for xmlid, user in actions.items():
            with self.subTest(action=xmlid):
                action = self.env.ref(xmlid)
                views = [(view_id, mode) for view_id, mode in action.views]
                views.append((action.search_view_id.id, 'search'))
                Model = self.env[action.res_model].with_user(user)
                result = Model.get_views(views)['views']
                self.assertEqual(set(result), {mode for _id, mode in views})
        # A phone opens cards, not a cramped list.
        for xmlid in ('printing_core.action_printing_spec',
                      'printing_estimation.action_printing_estimate',
                      'printing_production.action_printing_jobs',
                      'printing_production.action_printing_workorders'):
            action = self.env.ref(xmlid)
            self.assertEqual(action.mobile_view_mode, 'kanban')
            self.assertIn('kanban', action.view_mode.split(','))

    def test_11_job_form_hides_money_from_operators(self):
        view = self.env.ref('printing_production.printing_job_form')
        Production = self.env['mrp.production']

        def arch(user):
            return Production.with_user(user).get_view(view.id, 'form')['arch']
        self.assertIn('actual_margin', arch(self.estimator))
        self.assertNotIn('actual_margin', arch(self.operator))
        # Neither the tab nor the printed summary is offered to operators.
        self.assertIn('printing_job_cost', arch(self.estimator))
        self.assertNotIn('printing_job_cost', arch(self.operator))
        # Whoever runs jobs on the manufacturing screens has the same limits.
        press = new_test_user(
            self.env, 'ovw_press',
            'base.group_user,printing_core.group_printing_production,'
            'mrp.group_mrp_user')
        self.assertNotIn('actual_margin', arch(press))
        self.assertNotIn('printing_job_cost', arch(press))
        report = self.env.ref('printing_production.action_report_job_cost')

        def printable(user):
            bindings = self.env['ir.actions.actions'].with_user(
                user).get_bindings('mrp.production')
            return [action['id'] for action in bindings.get('report', ())]
        self.assertIn(report.id, printable(self.estimator))
        self.assertNotIn(report.id, printable(self.operator))
        # Withdrawing an approval is a production decision.
        self.assertIn('action_revoke_artwork', arch(press))
        self.assertNotIn('action_revoke_artwork', arch(self.estimator))
        # Every link to a job opens the Print Job form.
        job = self._job()
        self.assertEqual(job.get_formview_id(), view.id)
        self.assertFalse(Production.get_formview_id())

    def test_12_order_leads_to_its_jobs(self):
        arch = self.env['sale.order'].with_user(self.estimator).get_view(
            self.env.ref('sale.view_order_form').id, 'form')['arch']
        self.assertIn('action_view_printing_jobs', arch)
        job = self._job()
        order = job.sale_line_id.order_id.with_user(self.estimator)
        self.assertEqual(order.printing_job_count, 1)
        # One job opens directly, in the Print Job form.
        action = order.action_view_printing_jobs()
        form = self.env.ref('printing_production.printing_job_form').id
        self.assertEqual(action['views'], [(form, 'form')])
        self.assertEqual(action['res_id'], job.id)
        # Several jobs open as print jobs, not as manufacturing orders.
        self._job('Overview Second Job').sale_line_id = job.sale_line_id
        self.env.invalidate_all()
        action = order.action_view_printing_jobs()
        self.assertFalse(action.get('res_id'))
        self.assertEqual(action['views'], [
            (self.env.ref('printing_production.'
                          'mrp_production_list_printing').id, 'list'),
            (self.env.ref('printing_production.'
                          'printing_job_view_kanban').id, 'kanban'),
            (form, 'form')])

    def test_12b_cancelled_job_is_not_counted(self):
        """The manufacturing button compares its own count, which leaves
        cancelled orders out, with this one."""
        job = self._job()
        order = job.sale_line_id.order_id
        dropped = self._job('Overview Dropped Job')
        dropped.sale_line_id = job.sale_line_id
        self.env.invalidate_all()
        self.assertEqual(order.printing_job_count, 2)
        dropped.action_cancel()
        self.assertEqual(order.printing_job_count, 1)
        self.assertEqual(
            order.action_view_printing_jobs()['res_id'], job.id)

    def test_12c_workorders_running_first_finished_last(self):
        early = self._job('Overview Early', due=timedelta(days=1))
        later = self._job('Overview Later', due=timedelta(days=5))
        (early + later).action_approve_artwork()
        finished, startable = early.workorder_ids.sorted('id')
        running, waiting = later.workorder_ids.sorted('id')
        finished.state = 'done'
        startable.state = 'ready'
        running.state = 'progress'
        waiting.state = 'blocked'
        expected = running + startable + waiting + finished
        Workorder = self.env['mrp.workorder'].with_user(self.operator)
        for xmlid, mode in (('printing_workorder_view_list', 'list'),
                            ('printing_workorder_view_kanban', 'kanban')):
            view = self.env.ref(f'printing_production.{xmlid}')
            arch = etree.fromstring(Workorder.get_view(view.id, mode)['arch'])
            found = Workorder.search(
                [('id', 'in', expected.ids)], order=arch.get('default_order'))
            self.assertEqual(found.ids, expected.ids, xmlid)

    def test_13_workorder_says_what_it_waits_for(self):
        job = self._job(due=timedelta(days=-1))
        first, second = job.workorder_ids.sorted('id')
        self.assertTrue(first.job_artwork_waiting)
        self.assertEqual(first.job_waiting_for, 'artwork approval')
        job.action_approve_artwork()
        self.assertFalse(first.job_artwork_waiting)
        self.assertFalse(first.job_waiting_for)
        self.assertEqual(second.job_waiting_for, first.name)
        self.assertEqual(first.job_code, job.job_code)
        self.assertEqual(first.job_deadline, job.date_deadline)
        self.assertIn('Pantone 186', first.job_spec_brief)
        self.assertIn('4/1', first.job_spec_brief)
        late = self.env['mrp.workorder'].search([
            ('job_deadline', '<', 'now'), ('job_code', '=', job.job_code)])
        self.assertEqual(late, first + second)

    # ------------------------------------------------------------------
    # Printed documents
    # ------------------------------------------------------------------

    def _render(self, report_name, record, user=None):
        report = self.env['ir.actions.report']
        if user:
            report = report.with_user(user)
        content = report._render_qweb_html(report_name, record.ids)[0]
        return html.fromstring(content)

    def test_14_job_ticket_for_the_press(self):
        job = self._job(due=timedelta(days=4))
        name = 'printing_production.report_job_ticket'
        # The operator prints it with production rights only.
        ticket = self._render(name, job, self.operator)
        text = ' '.join(ticket.text_content().split())
        for expected in (job.job_code, 'Overview Flyer Job',
                         'Overview Customer', '148 × 210 mm', '4/1',
                         'Trim to 148x210', 'Pantone 186 on the logo',
                         'DO NOT PRINT'):
            self.assertIn(expected, text)
        codes = ticket.xpath("//img[contains(@src, 'data:image/png')]")
        self.assertEqual(len(codes), 2, "job code barcode and link QR code")
        # One sign-off row per operation, with room to write.
        self.assertEqual(
            len(ticket.xpath("//table[@name='signoff']/tbody/tr")),
            len(job.workorder_ids))
        # Sheets to print include the overs of the committed estimate.
        row = job.get_job_ticket_components()[0]
        self.assertEqual(row['total_sheets'],
                         row['net_sheets'] + row['waste_sheets'])
        self.assertEqual(row['total_sheets'],
                         job.move_raw_ids.product_uom_qty)

        job.action_approve_artwork()
        text = self._render(name, job, self.operator).text_content()
        self.assertNotIn('DO NOT PRINT', text)

    def test_15_customer_sees_one_price_per_quantity(self):
        """Two presses can run the job, so the estimate has two options per
        quantity; the quotation must not show two prices for one quantity."""
        estimate = self._quote(quantities=(1000, 2000))
        self.assertGreaterEqual(len(estimate.option_ids), 4)
        order = estimate.sale_order_id
        order.validity_date = fields.Date.today() + timedelta(days=30)
        # The customer chose the dearer machine for the first quantity.
        dearer = estimate.option_ids.filtered(
            lambda o: o.quantity == 1000).sorted('price_total')[-1]
        dearer.action_select()
        document = self._render('sale.report_saleorder', order)
        block = document.xpath("//div[@name='printing_quantity_options']")[0]
        rows = block.xpath('.//tbody/tr')
        self.assertEqual(len(rows), 2)
        self.assertIn('Selected', rows[0].text_content())
        self.assertNotIn('Selected', rows[1].text_content())
        cheapest = estimate.option_ids.filtered(
            lambda o: o.quantity == 2000).sorted('price_total')[0]
        for row, option in zip(rows, (dearer, cheapest)):
            self.assertIn(formatLang(
                self.env, option.price_total,
                digits=option.currency_id.decimal_places), row.text_content())
        self.assertIn('valid until', block.text_content())
        # A new version that is not quoted yet leaves the offer the customer
        # holds as it was.
        version = self.env['printing.estimate'].browse(
            estimate.action_new_version()['res_id'])
        version.action_compute()
        version.action_approve()
        self.assertEqual(estimate.state, 'superseded')
        document = self._render('sale.report_saleorder', order)
        block = document.xpath("//div[@name='printing_quantity_options']")
        self.assertEqual(len(block[0].xpath('.//tbody/tr')), 2)

    def _options_block(self, order):
        document = self._render('sale.report_saleorder', order)
        return document.xpath("//div[@name='printing_quantity_options']")

    def test_16_options_table_repeats_the_order_line(self):
        """The row marked Selected must not show another price than the line
        above it once the salesperson gave a discount."""
        estimate = self._quote(quantities=(1000, 2000))
        order = estimate.sale_order_id
        line = order.order_line
        line.tax_ids = [Command.clear()]
        option = line.printing_estimate_option_id

        def money(value):
            return formatLang(
                self.env, value, digits=order.currency_id.decimal_places)

        def selected_rows():
            return [row.text_content() for row
                    in self._options_block(order)[0].xpath('.//tbody/tr')
                    if 'Selected' in row.text_content()]
        line.discount = 10
        self.assertAlmostEqual(
            line.price_subtotal, option.price_total * 0.9, delta=1)
        row, = selected_rows()
        self.assertIn(money(line.price_subtotal), row)
        self.assertIn(money(line.price_reduce_taxexcl), row)
        self.assertNotIn(money(option.price_total), row)
        # Same for a price agreed by hand.
        line.write({'discount': 0, 'price_unit': option.price_unit * 2})
        row, = selected_rows()
        self.assertIn(money(line.price_subtotal), row)
        self.assertNotIn(money(option.price_total), row)
        # Another quantity than the option was priced for: no row is what
        # the quotation sells, so none may claim it.
        line.product_uom_qty = option.quantity + 500
        self.assertFalse(selected_rows())
        self.assertNotIn(
            'quoted above', self._options_block(order)[0].text_content())

    def test_17_one_quantity_needs_no_options_table(self):
        estimate = self._quote(quantities=(1000,))
        self.assertGreater(len(estimate.option_ids), 1, "one per machine")
        self.assertFalse(self._options_block(estimate.sale_order_id))


@tagged('post_install', '-at_install', 'printing_production')
class TestOverviewSplitJob(PrintingProductionCommon):

    def test_orders_in_hand_shrink_with_a_partial_completion(self):
        _spec, estimate, _order, job = self._confirmed_job()
        option = estimate.committed_option_id
        Production = self.env['mrp.production']
        price, margin = Production._overview_in_hand()
        rest = self._split_job(job, 4000)
        self.assertEqual(job.state, 'done')
        self.assertEqual(rest.product_qty, 1000)
        price_left, margin_left = Production._overview_in_hand()
        self.assertAlmostEqual(
            price - price_left, option.price_total * 0.8, delta=1)
        self.assertAlmostEqual(
            margin - margin_left, option.margin_amount * 0.8, delta=1)


@tagged('post_install', '-at_install', 'printing_production')
class TestOverviewCompanyCurrency(PrintingProductionCommon):
    """The job belongs to a second company that keeps its books in another
    currency than the company the reader works in."""

    @classmethod
    def _get_fixture_env(cls):
        env = cls.env
        cls.main_company = env.company
        cls.currency = env['res.currency'].create({
            'name': 'PQC', 'symbol': 'PQC', 'rounding': 0.01,
            'rate_ids': [Command.create({
                'name': fields.Date.today() - timedelta(days=1),
                'rate': 250.0, 'company_id': False})]})
        cls.shop_company = env['res.company'].create({
            'name': 'Second Print Shop', 'currency_id': cls.currency.id})
        env.user.company_ids += cls.shop_company
        return env(context=dict(env.context, allowed_company_ids=[
            cls.shop_company.id, cls.main_company.id]))

    def test_amounts_are_converted_to_the_current_company(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        self.assertEqual(job.company_id, self.shop_company)
        self.patch(
            self.env.registry['mrp.production'], '_actual_cost_by_bucket',
            lambda production: {
                'material': 100000.0, 'machine': 0.0, 'finishing': 0.0,
                'outsource': 0.0, 'waste': 50000.0, 'revenue': 900000.0})
        # The margin counts from the invoice of the job on, not from revenue.
        self.patch(
            self.env.registry['mrp.production'], '_is_job_invoiced',
            lambda production: True)
        job.invalidate_recordset()
        currency = self.main_company.currency_id

        def converted(amount):
            return self.currency._convert(
                amount, currency, self.main_company, fields.Date.today())
        Production = self.env['mrp.production'].with_context(
            allowed_company_ids=[self.main_company.id, self.shop_company.id])
        self.assertEqual(Production.env.company, self.main_company)
        self.assertNotAlmostEqual(converted(50000.0), 50000.0, delta=1)
        result = Production._overview_month_result(job)
        self.assertAlmostEqual(result['waste'], converted(50000.0))
        self.assertAlmostEqual(
            result['margin'], converted(job.actual_margin))
        self.assertTrue(job.planned_margin)
        self.assertIn(
            format_amount(
                self.env, converted(job.planned_margin), currency),
            Production._overview_card_result(job)['result'])
