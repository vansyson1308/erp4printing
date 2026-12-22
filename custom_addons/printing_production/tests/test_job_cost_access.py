# Part of the Printing ERP Reference Product. License: LGPL-3.
from lxml import etree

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

    def _open_view(self, user, xmlid, jobs):
        """What the web client does: load the view, then read its fields.

        :return: id of the view that was served, its arch, and the records
        """
        self.env.flush_all()
        self.env.invalidate_all()
        view = self.env.ref(f'printing_production.{xmlid}')
        Production = self.env['mrp.production'].with_user(user)
        served = Production.get_views([(view.id, view.type)])['views'][
            view.type]
        records = Production.web_search_read(
            [('id', 'in', jobs.ids)], Production._get_fields_spec(served),
            order='date_deadline, id')['records']
        return served['id'], etree.fromstring(served['arch']), records

    def _job_roles(self):
        """{role: user}; the operator stands between the others because the
        cache of views is shared by all users."""
        return {
            # Sells print jobs without any printing role.
            'salesperson': self._user(
                'role_sales', 'sales_team.group_sale_salesman'),
            'estimator': self._user(
                'role_estimator', 'printing_core.group_printing_estimator'),
            'operator': self._operator(),
            'selling estimator': self._user(
                'role_selling', 'printing_core.group_printing_estimator',
                'sales_team.group_sale_salesman'),
            'manager': self._user(
                'role_manager', 'printing_core.group_printing_manager'),
        }

    def test_every_role_opens_print_jobs(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        roles = self._job_roles()
        # Seen by the salesperson as their own order, and by the selling
        # estimator as the order of somebody else.
        order.user_id = roles['salesperson']
        job_code, order_name = job.job_code, order.name
        summary = self.env.ref(
            'printing_production.printing_job_form_summary').id
        action = self.env.ref('printing_production.action_printing_jobs')
        for role, user in roles.items():
            with self.subTest(role=role):
                # All the views of the menu are loaded at once.
                self.env['mrp.production'].with_user(user).get_views(
                    [*action.views, (action.search_view_id.id, 'search')],
                    {'toolbar': True, 'load_filters': True,
                     'action_id': action.id})
                for xmlid in ('mrp_production_list_printing',
                              'printing_job_view_kanban'):
                    _id, _arch, records = self._open_view(user, xmlid, job)
                    self.assertEqual(records[0]['job_code'], job_code)
                    self.assertEqual(
                        records[0]['job_partner_id']['id'], self.partner.id)
                if role == 'operator':
                    form = Form(job.with_user(user),
                                'printing_production.printing_job_form')
                    self.assertEqual(form._view['tree'].get('create'), '0')
                    self.assertIn('move_raw_ids', form._view['fields'])
                    self.assertEqual(form.job_code, job_code)
                    self.assertEqual(form.outsource_po_count, 1)
                    continue
                view_id, arch, records = self._open_view(
                    user, 'printing_job_form', job)
                self.assertEqual(view_id, summary)
                self.assertEqual(arch.get('edit'), '0')
                self.assertFalse(arch.findall('.//button'))
                values = records[0]
                self.assertEqual(values['job_code'], job_code)
                self.assertEqual(values['job_order_name'], order_name)
                self.assertEqual(values['outsource_po_count'], 1)
                self.assertEqual(
                    values['job_progress'],
                    '0 of 3 operations done — Waiting for artwork approval')
                # Costs stay with whoever prices the work.
                self.assertEqual(
                    'planned_total_cost' in values, role != 'salesperson')
                self.assertEqual(
                    'printing_spec_id' in values, role != 'salesperson')

    def test_job_cost_list_and_search_box(self):
        _spec, estimate, _order, job = self._confirmed_job()
        planned = estimate.committed_option_id.planned_cost
        roles = self._job_roles()
        for role in ('estimator', 'selling estimator', 'manager'):
            with self.subTest(role=role):
                _id, _arch, records = self._open_view(
                    roles[role], 'mrp_production_list_job_cost', job)
                self.assertAlmostEqual(
                    records[0]['planned_total_cost'], planned, places=2)
                # "Job, title or customer" of the search box.
                Production = self.env['mrp.production'].with_user(roles[role])
                self.assertIn(job.id, Production.search([
                    '|', ('printing_spec_id.title', 'ilike', 'Prod Flyer'),
                    ('printing_spec_id.partner_id', 'ilike', 'Prod Cust'),
                ]).ids)

    def test_links_to_a_job_open_the_summary(self):
        _spec, _estimate, order, job = self._confirmed_job()
        seller = self._job_roles()['selling estimator']
        order.user_id = seller
        summary = self.env.ref(
            'printing_production.printing_job_form_summary').id
        Production = self.env['mrp.production'].with_user(seller)
        for views in (
                order.with_user(seller).action_view_printing_jobs()['views'],
                Production._overview_job_form_action(job)['views'],
                [(job.with_user(seller).get_formview_id(), 'form')]):
            self.assertEqual(
                Production.get_views(views)['views']['form']['id'], summary)

    def test_order_count_of_somebody_elses_order(self):
        _spec, _estimate, order, job = self._confirmed_job()
        order.user_id = self._user(
            'count_owner', 'sales_team.group_sale_salesman')
        seller = self._user('count_other', 'sales_team.group_sale_salesman')
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual(
            job.with_user(seller).read(['sale_order_count'])[0][
                'sale_order_count'], 1)

    def test_progress_in_words(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        first, second, _third = job.workorder_ids
        first.state = 'done'
        self.env.flush_all()
        self.assertEqual(
            job.job_progress,
            f'1 of 3 operations done — Next: {second.name} · '
            f'{second.workcenter_id.name}')
        second.state = 'progress'
        self.assertEqual(
            job.job_progress,
            f'1 of 3 operations done — Now: {second.name} · '
            f'{second.workcenter_id.name}')
        job.workorder_ids.state = 'done'
        self.assertEqual(job.job_progress, '3 of 3 operations done')

    def test_both_forms_show_the_same_job_cost(self):
        """The page is written twice: a view cannot borrow half of another."""
        def page(xmlid):
            arch = self.env.ref(
                f'printing_production.{xmlid}')._get_combined_arch()
            [node] = arch.xpath("//page[@name='printing_job_cost']")
            return [(child.tag, dict(child.attrib),
                     ' '.join((child.text or '').split()))
                    for child in node.iter(etree.Element)]
        self.assertEqual(
            page('printing_job_form'), page('printing_job_form_summary'))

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
