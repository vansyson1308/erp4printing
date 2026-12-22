# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo.exceptions import AccessError
from odoo.tests import Form, tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobCostAccess(PrintingProductionCommon):

    def test_operator_uses_job_but_not_its_margin(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job = job.with_user(self._operator())
        self.assertTrue(job.read(['job_code', 'job_quantity_display'])[0])
        for field in ('planned_total_cost', 'actual_total_cost',
                      'planned_margin', 'actual_revenue',
                      'job_cost_table_html'):
            with self.assertRaises(AccessError):
                job.read([field])
        with self.assertRaises(AccessError):
            job.get_job_cost_rows()

    def test_estimator_reads_summary_without_other_roles(self):
        _spec, estimate, _order, job = self._confirmed_job()
        estimator = self._user(
            'cost_estimator', 'printing_core.group_printing_estimator')
        job = job.with_user(estimator)
        self.assertEqual(len(job.get_job_cost_rows()), 6)
        self.assertAlmostEqual(
            job.read(['planned_total_cost'])[0]['planned_total_cost'],
            estimate.committed_option_id.planned_cost, places=2)
        self.assertTrue(job.job_cost_table_html)

    def test_every_role_opens_the_job_form(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        # A salesperson limited to their own orders, and not to this one.
        order.user_id = self._user(
            'form_owner', 'sales_team.group_sale_salesman')
        job_code = job.job_code
        users = {
            'salesperson': self._user(
                'form_sales', 'printing_core.group_printing_estimator',
                'sales_team.group_sale_salesman'),
            'estimator': self._user(
                'form_estimator', 'printing_core.group_printing_estimator'),
            'manager': self._user(
                'form_manager', 'printing_core.group_printing_manager'),
            'operator': self._operator(),
        }
        for role, user in users.items():
            with self.subTest(role=role):
                self.env.flush_all()
                self.env.invalidate_all()
                form = Form(job.with_user(user),
                            'printing_production.printing_job_form')
                self.assertEqual(form.job_code, job_code)
                self.assertEqual(form.outsource_po_count, 1)
                if role == 'salesperson':
                    self.assertEqual(form.sale_order_count, 1)
        # The operations tab, when the shop shows it to everybody.
        self.env.invalidate_all()
        workorders = job.workorder_ids.with_user(users['salesperson'])
        self.assertEqual(len(workorders.read(
            ['time_ids', 'duration', 'is_user_working', 'working_state'])), 3)

    def test_operator_cannot_read_estimates(self):
        """The cost buildup is out of reach over RPC too, not only hidden."""
        _spec, estimate, _order, job = self._confirmed_job()
        operator = self._operator()
        for records in (estimate, estimate.option_ids,
                        estimate.option_ids.line_ids):
            records = records.with_user(operator)
            with self.assertRaises(AccessError):
                records.read(['display_name'])
            with self.assertRaises(AccessError):
                records.search_count([])
        # The specification they work from stays open to them.
        Form(estimate.spec_id.with_user(operator),
             'printing_core.printing_spec_view_form')
        self.assertEqual(
            job.with_user(operator).printing_spec_id.title, 'Prod Flyer Job')

    def test_operator_runs_the_operations(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        job.action_assign()
        self.env.flush_all()
        first = job.workorder_ids.sorted('id')[0].with_user(self._operator())
        first.button_start()
        self.assertEqual(first.state, 'progress')
        first.button_finish()
        self.assertEqual(first.state, 'done')

    def test_operator_runs_a_split_job_to_the_end(self):
        """No step of production needs the right to read the estimate."""
        _spec, estimate, _order, job = self._confirmed_job(with_foil=True)
        self.env.flush_all()
        job = job.with_user(self._operator())
        self.assertTrue(job.job_spec_brief)
        job.action_approve_artwork()
        job.action_revoke_artwork()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = 2000
        job.move_raw_ids.picked = True
        self.env.flush_all()
        wizard = Form.from_action(
            job.env, job.button_mark_done()).save()
        wizard.action_backorder()
        backorder = job.production_group_id.production_ids - job
        self.assertEqual(backorder.job_code, job.job_code)
        self.assertEqual(backorder.sudo().printing_estimate_option_id,
                         estimate.committed_option_id)
        self.assertTrue(backorder.get_job_ticket_components())
        backorder.action_cancel()
        self.assertEqual(
            (job + backorder).mapped('state'), ['done', 'cancel'])
        self.assertFalse(job.sudo().bom_id.active)

    def test_plain_salesperson_keeps_orders_and_leads(self):
        """Sales users without a printing role use Odoo as before."""
        _spec, _estimate, order = self._quotation(others=(10000,))
        lead = self.env['crm.lead'].create({
            'name': 'Prod Enquiry', 'type': 'opportunity',
            'partner_id': self.partner.id})
        seller = self._user('plain_sales',
                            'sales_team.group_sale_salesman_all_leads')
        for record, view in ((order, 'sale.view_order_form'),
                             (lead, 'crm.crm_lead_view_form')):
            Form(record.with_user(seller), view)
        content = self.env['ir.actions.report'].with_user(
            seller)._render_qweb_html(
                'sale.report_saleorder', order.ids)[0]
        self.assertIn(b'printing_quantity_options', content)
