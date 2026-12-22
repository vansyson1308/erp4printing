# Part of the Printing ERP Reference Product. License: LGPL-3.
"""End-to-end production integration tests (Candidate-B contract).

Covers the acceptance requirements of the build brief: generation,
snapshot immutability, gates, backorder propagation, scrap, outsourcing,
delivery, invoicing and the Job Cost Summary — without regressing the
spike-proven runtime semantics.
"""
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, TransactionCase, tagged


@tagged('post_install', '-at_install', 'printing_production')
class TestProductionFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.user.group_ids += env.ref('mrp.group_mrp_routings')
        cls.warehouse = env['stock.warehouse'].search(
            [('company_id', '=', env.company.id)], limit=1)
        cls.partner = env['res.partner'].create({'name': 'Prod Customer'})
        cls.vendor = env['res.partner'].create(
            {'name': 'Prod Foil Vendor', 'is_company': True})
        cls.paper = env['product.product'].create({
            'name': 'Prod Paper 150gsm 650x920',
            'type': 'consu', 'is_storable': True,
            'is_printing_material': True, 'material_type': 'paper',
            'gsm': 150, 'sheet_width_mm': 650, 'sheet_height_mm': 920,
            'standard_price': 2000,
        })
        cls.foil_service = env['product.product'].create({
            'name': 'Prod Foil Service', 'type': 'service',
            'purchase_ok': True})
        cls.family = env['printing.product.family'].create({
            'name': 'Prod Flyer', 'code': 'PRODFLYER',
            'default_body_material_id': cls.paper.id,
            'require_artwork_gate': True,
        })
        cls.wc_press = env['mrp.workcenter'].create({
            'name': 'Prod Press', 'costs_hour': 400000,
            'is_printing_press': True})
        cls.wc_cut = env['mrp.workcenter'].create({
            'name': 'Prod Cutter', 'costs_hour': 150000})
        cls.wc_ctp = env['mrp.workcenter'].create({
            'name': 'Prod CTP', 'costs_hour': 150000})
        cls.p_print = env['printing.process'].create({
            'name': 'Prod Offset', 'code': 'PROD_OFFSET',
            'category': 'printing', 'quantity_basis': 'impression',
            'sequence': 10})
        cls.p_plate = env['printing.process'].create({
            'name': 'Prod Plate', 'code': 'PROD_PLATE',
            'category': 'prepress', 'quantity_basis': 'plate',
            'sequence': 5})
        cls.p_cut = env['printing.process'].create({
            'name': 'Prod Cut', 'code': 'PROD_CUT',
            'category': 'finishing', 'quantity_basis': 'press_sheet',
            'sequence': 20})
        cls.p_foil = env['printing.process'].create({
            'name': 'Prod Foil', 'code': 'PROD_FOIL',
            'category': 'finishing', 'quantity_basis': 'finished_unit',
            'sequence': 30})
        env['printing.process.resource'].create([
            {'process_id': cls.p_print.id, 'resource_type': 'workcenter',
             'workcenter_id': cls.wc_press.id,
             'run_rate_basis': 'per_1000_impressions',
             'run_rate_value': 180000, 'run_speed_per_hour': 8000,
             'setup_time_min': 45, 'setup_cost': 350000,
             'requires_plates': True, 'waste_setup_sheets': 100,
             'waste_run_pct': 2.0, 'is_preferred': True},
            {'process_id': cls.p_plate.id, 'resource_type': 'workcenter',
             'workcenter_id': cls.wc_ctp.id, 'run_rate_basis': 'per_unit',
             'run_rate_value': 140000, 'run_speed_per_hour': 12,
             'is_preferred': True},
            {'process_id': cls.p_cut.id, 'resource_type': 'workcenter',
             'workcenter_id': cls.wc_cut.id, 'run_rate_basis': 'per_sheet',
             'run_rate_value': 30, 'run_speed_per_hour': 5000,
             'setup_cost': 50000, 'is_preferred': True},
            {'process_id': cls.p_foil.id, 'resource_type': 'vendor',
             'vendor_id': cls.vendor.id,
             'service_product_id': cls.foil_service.id,
             'run_rate_basis': 'per_unit', 'run_rate_value': 900,
             'setup_cost': 400000, 'is_preferred': True},
        ])
        cls.env['stock.quant']._update_available_quantity(
            cls.paper, cls.warehouse.lot_stock_id, 10000)

    def _confirmed_job(self, quantity=5000, with_foil=False):
        finishing = [Command.create({'process_id': self.p_cut.id})]
        if with_foil:
            finishing.append(Command.create({'process_id': self.p_foil.id}))
        spec = self.env['printing.spec'].create({
            'partner_id': self.partner.id,
            'family_id': self.family.id,
            'title': 'Prod Flyer Job',
            'finished_width_mm': 148, 'finished_height_mm': 210,
            'component_ids': [Command.create({
                'role': 'body', 'material_id': self.paper.id,
                'colours_front': 4, 'colours_back': 4})],
            'finishing_ids': finishing,
            'quantity_ids': [Command.create({'quantity': quantity})],
        })
        estimate = self.env['printing.estimate'].create({'spec_id': spec.id})
        estimate.action_compute()
        estimate.action_approve()
        estimate.selected_option_id.action_select()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        order.action_confirm()
        job = self.env['mrp.production'].search([
            ('printing_estimate_option_id', '=',
             estimate.committed_option_id.id)], limit=1)
        return spec, estimate, order, job

    def test_01_job_generation_candidate_b(self):
        spec, estimate, order, job = self._confirmed_job()
        option = estimate.committed_option_id
        self.assertTrue(job, "confirming the order must create the job")
        self.assertTrue(job.is_printing_job)
        self.assertTrue(job.job_code)
        self.assertEqual(job.state, 'confirmed')
        self.assertEqual(job.product_qty, option.quantity)
        self.assertEqual(job.sale_line_id, order.order_line)
        # Candidate B: generated BoM snapshot on the standard path.
        bom = job.bom_id
        self.assertTrue(bom.is_printing_snapshot)
        self.assertEqual(bom.consumption, 'flexible')
        self.assertEqual(bom.printing_estimate_option_id, option)
        self.assertEqual(len(job.move_raw_ids), 1)
        material_line = option.line_ids.filtered(
            lambda l: l.section == 'material')
        self.assertEqual(job.move_raw_ids.product_uom_qty,
                         material_line.quantity,
                         "raw demand must include spoilage allowance")
        # Operations materialized with dependencies (plate -> print -> cut).
        self.assertEqual(len(job.workorder_ids), 3)
        workorders = job.workorder_ids.sorted('id')
        self.assertTrue(workorders[1].blocked_by_workorder_ids)
        self.assertTrue(workorders[2].blocked_by_workorder_ids)
        # Spec locked by commitment.
        self.assertEqual(spec.state, 'locked')

    def test_02_snapshot_immutability(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        with self.assertRaises(UserError):
            job.bom_id.product_qty = 999
        with self.assertRaises(UserError):
            job.bom_id.bom_line_ids.unlink()

    def test_03_artwork_gate_blocks_start(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_assign()
        self.assertTrue(job.artwork_required)
        with self.assertRaises(UserError):
            job.workorder_ids.sorted('id')[0].button_start()
        job.action_approve_artwork()
        self.assertTrue(job.artwork_approved)
        job.workorder_ids.sorted('id')[0].button_start()

    def test_04_backorder_propagates_job_refs(self):
        spec, estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = 2000
        job.move_raw_ids.picked = True
        action = job.button_mark_done()
        self.assertIsInstance(action, dict)
        wizard = Form.from_action(self.env, action).save()
        wizard.action_backorder()
        backorder = job.production_group_id.production_ids - job
        self.assertTrue(backorder)
        self.assertEqual(backorder.job_code, job.job_code)
        self.assertEqual(backorder.printing_spec_id, spec)
        self.assertEqual(backorder.printing_estimate_option_id,
                         estimate.committed_option_id)
        self.assertTrue(backorder.artwork_approved)
        self.assertEqual(backorder.sale_line_id, job.sale_line_id)

    def test_05_outsource_po_generated_and_costed(self):
        _spec, estimate, _order, job = self._confirmed_job(with_foil=True)
        po_lines = job.outsource_po_line_ids
        self.assertTrue(po_lines, "outsourced foil must create a job PO")
        po = po_lines.order_id
        self.assertEqual(po.partner_id, self.vendor)
        outsource_planned = sum(estimate.committed_option_id.line_ids.filtered(
            lambda l: l.section == 'outsource').mapped('amount'))
        self.assertAlmostEqual(
            sum(line.price_subtotal for line in po_lines),
            outsource_planned, places=0)
        po.button_confirm()
        self.assertAlmostEqual(job.actual_outsource_cost,
                               outsource_planned, places=0)
        # Billing replaces the PO approximation with the billed amount.
        po.action_create_invoice()
        bill = po.invoice_ids
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        self.assertAlmostEqual(job.actual_outsource_cost,
                               outsource_planned, places=0)

    def test_06_full_flow_costs_delivery_invoice(self):
        _spec, estimate, order, job = self._confirmed_job()
        option = estimate.committed_option_id
        job.action_approve_artwork()
        job.action_assign()
        # Record deterministic real durations (inverse creates time logs).
        for workorder in job.workorder_ids:
            workorder.duration = 60.0
        # Scrap 50 sheets of make-ready waste against the job.
        scrap = self.env['stock.scrap'].create({
            'product_id': self.paper.id,
            'scrap_qty': 50.0,
            'product_uom_id': self.paper.uom_id.id,
            'production_id': job.id,
        })
        scrap.action_validate()
        job.qty_producing = job.product_qty
        job.move_raw_ids.picked = True
        job.button_mark_done()
        self.assertEqual(job.state, 'done')
        # Planned figures mirror the committed option.
        self.assertAlmostEqual(job.planned_total_cost, option.planned_cost)
        self.assertAlmostEqual(job.planned_revenue, option.price_total)
        # Actuals: materials valued, machine time costed, scrap tracked.
        self.assertGreater(job.actual_material_cost, 0)
        self.assertGreater(job.actual_machine_cost, 0)
        self.assertGreater(job.actual_finishing_cost, 0)
        self.assertAlmostEqual(job.actual_waste_cost, 50 * 2000.0, places=0)
        rows = job.get_job_cost_rows()
        self.assertEqual(len(rows), 6)
        # Deliver against the sale order.
        delivery = order.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing')
        self.assertTrue(delivery)
        delivery.action_assign()
        delivery.move_ids.picked = True
        delivery.button_validate()
        self.assertEqual(order.order_line.qty_delivered, job.product_qty)
        # Invoice and check revenue lands on the job.
        invoice = order._create_invoices()
        invoice.action_post()
        self.assertAlmostEqual(job.actual_revenue,
                               order.order_line.price_subtotal, places=0)
        self.assertAlmostEqual(
            job.actual_margin, job.actual_revenue - job.actual_total_cost)
        # Snapshot BoM archived after the job chain completes.
        self.assertFalse(job.bom_id.active)
        # An operator has no accounting rights and still opens the job.
        operator = self.env['res.users'].create({
            'name': 'Flow Operator', 'login': 'flow_operator',
            'group_ids': [Command.set([
                self.env.ref('printing_core.group_printing_production').id,
                self.env.ref('mrp.group_mrp_user').id])],
        })
        self.env.invalidate_all()
        counts = job.with_user(operator).read(
            ['job_delivery_count', 'job_invoice_count'])[0]
        self.assertEqual(
            (counts['job_delivery_count'], counts['job_invoice_count']),
            (1, 1))

    def test_08_artwork_gate_authorization(self):
        """Audit: sales users (who hold upstream MO write via sale_mrp)
        must not be able to operate the artwork gate; estimators can READ
        the job cost rollup."""
        _spec, _estimate, _order, job = self._confirmed_job()
        sales = self.env['res.users'].create({
            'name': 'Gate Sales', 'login': 'gate_sales',
            'group_ids': [Command.set([
                self.env.ref('printing_core.group_printing_estimator').id,
                self.env.ref('sales_team.group_sale_salesman').id,
                self.env.ref('base.group_user').id])],
        })
        with self.assertRaises(UserError):
            job.with_user(sales).action_approve_artwork()
        with self.assertRaises(UserError):
            job.with_user(sales).write({'artwork_approved': True})
        # Estimator read of the cost rollup works (privileged aggregation).
        data = job.with_user(sales).read(
            ['job_code', 'planned_total_cost', 'actual_total_cost'])
        self.assertTrue(data[0]['job_code'])

    def test_09_overview_kpis_match_records(self):
        """§67: every Overview figure must come from actual records."""
        _spec, estimate, order, job = self._confirmed_job()
        data = self.env['mrp.production'].get_prentiq_overview_data()
        active_count = self.env['mrp.production'].search_count([
            ('is_printing_job', '=', True),
            ('state', 'in', ('draft', 'confirmed', 'progress', 'to_close'))])
        self.assertEqual(int(data['kpis'][1]['value']), active_count)
        open_quotes = self.env['sale.order'].search_count([
            ('state', 'in', ('draft', 'sent')),
            ('order_line.printing_estimate_id', '!=', False)])
        self.assertEqual(int(data['kpis'][0]['value']), open_quotes)
        pipeline_total = sum(stage['count'] for stage in data['pipeline'])
        all_jobs = self.env['mrp.production'].search_count(
            [('is_printing_job', '=', True), ('state', '!=', 'cancel')])
        self.assertEqual(pipeline_total, all_jobs)
        job_card = [c for c in data['jobs'] if c['id'] == job.id]
        self.assertTrue(job_card, "confirmed job must appear on the overview")
        self.assertEqual(job_card[0]['job_code'], job.job_code)

    def test_07_rate_change_does_not_rewrite_history(self):
        _spec, estimate, _order, job = self._confirmed_job()
        option = estimate.committed_option_id
        planned_before = job.planned_total_cost
        material_rate_before = option.line_ids.filtered(
            lambda l: l.section == 'material').rate
        self.paper.standard_price = 9999
        self.paper.printing_estimating_rate = 8888
        self.assertEqual(job.planned_total_cost, planned_before)
        self.assertEqual(option.line_ids.filtered(
            lambda l: l.section == 'material').rate, material_rate_before)
