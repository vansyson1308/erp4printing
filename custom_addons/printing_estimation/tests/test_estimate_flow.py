# Part of the Printing ERP Reference Product. License: LGPL-3.
"""ORM/domain tests: estimate lifecycle, immutability, quotation bridge."""
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install', 'printing_flow')
class TestEstimateFlow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.partner = env['res.partner'].create({'name': 'Flow Customer'})
        cls.paper = env['product.product'].create({
            'name': 'Flow Paper 150gsm 650x920',
            'type': 'consu', 'is_storable': True,
            'is_printing_material': True, 'material_type': 'paper',
            'gsm': 150, 'sheet_width_mm': 650, 'sheet_height_mm': 920,
            'standard_price': 2000, 'printing_estimating_rate': 2100,
        })
        cls.family = env['printing.product.family'].create({
            'name': 'Flow Flyer', 'code': 'FLOWFLYER',
            'default_body_material_id': cls.paper.id,
            'default_quantities': '1000,5000',
        })
        cls.wc_press = env['mrp.workcenter'].create({
            'name': 'Flow Press', 'costs_hour': 400000,
            'is_printing_press': True,
        })
        cls.wc_cut = env['mrp.workcenter'].create({
            'name': 'Flow Cutter', 'costs_hour': 150000})
        cls.wc_ctp = env['mrp.workcenter'].create({
            'name': 'Flow CTP', 'costs_hour': 150000})
        cls.p_print = env['printing.process'].create({
            'name': 'Flow Offset', 'code': 'FLOW_OFFSET',
            'category': 'printing', 'quantity_basis': 'impression'})
        cls.p_plate = env['printing.process'].create({
            'name': 'Flow Plate', 'code': 'FLOW_PLATE',
            'category': 'prepress', 'quantity_basis': 'plate'})
        cls.p_cut = env['printing.process'].create({
            'name': 'Flow Cut', 'code': 'FLOW_CUT',
            'category': 'finishing', 'quantity_basis': 'press_sheet'})
        cls.r_press = env['printing.process.resource'].create({
            'process_id': cls.p_print.id, 'resource_type': 'workcenter',
            'workcenter_id': cls.wc_press.id,
            'run_rate_basis': 'per_1000_impressions', 'run_rate_value': 180000,
            'run_speed_per_hour': 8000, 'setup_time_min': 45,
            'setup_cost': 350000, 'requires_plates': True,
            'waste_setup_sheets': 100, 'waste_run_pct': 2.0,
            'is_preferred': True})
        cls.r_plate = env['printing.process.resource'].create({
            'process_id': cls.p_plate.id, 'resource_type': 'workcenter',
            'workcenter_id': cls.wc_ctp.id,
            'run_rate_basis': 'per_unit', 'run_rate_value': 140000,
            'run_speed_per_hour': 12, 'is_preferred': True})
        cls.r_cut = env['printing.process.resource'].create({
            'process_id': cls.p_cut.id, 'resource_type': 'workcenter',
            'workcenter_id': cls.wc_cut.id,
            'run_rate_basis': 'per_sheet', 'run_rate_value': 30,
            'run_speed_per_hour': 5000, 'setup_cost': 50000,
            'is_preferred': True})
        cls.spec = env['printing.spec'].create({
            'partner_id': cls.partner.id,
            'family_id': cls.family.id,
            'title': 'Flow Flyer Job',
            'finished_width_mm': 148, 'finished_height_mm': 210,
            'component_ids': [Command.create({
                'role': 'body', 'material_id': cls.paper.id,
                'colours_front': 4, 'colours_back': 4})],
            'finishing_ids': [Command.create({'process_id': cls.p_cut.id})],
            'quantity_ids': [Command.create({'quantity': 1000}),
                             Command.create({'quantity': 5000})],
        })

    def _computed_estimate(self):
        estimate = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id})
        estimate.action_compute()
        return estimate

    def test_compute_creates_options_per_quantity(self):
        estimate = self._computed_estimate()
        self.assertEqual(estimate.state, 'computed')
        self.assertEqual(len(estimate.option_ids), 2)
        self.assertEqual(sorted(estimate.option_ids.mapped('quantity')),
                         [1000.0, 5000.0])
        self.assertTrue(estimate.selected_option_id)
        for option in estimate.option_ids:
            self.assertGreater(option.planned_cost, 0)
            self.assertGreater(option.price_unit, 0)
            sections = set(option.line_ids.mapped('section'))
            self.assertIn('material', sections)
            self.assertIn('printing', sections)
            self.assertIn('prepress', sections)
            self.assertTrue(option.calc_trace)

    def test_cost_basis_estimating_rate_snapshot(self):
        estimate = self._computed_estimate()
        material_line = estimate.option_ids[0].line_ids.filtered(
            lambda l: l.section == 'material')
        self.assertEqual(material_line.rate, 2100,
                         "estimating_rate basis must use the estimating rate")
        self.assertEqual(material_line.rate_source, 'estimating_rate')

    def test_approved_estimate_is_immutable_and_rate_change_safe(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        old_cost = estimate.option_ids[0].planned_cost
        old_rate = estimate.option_ids[0].line_ids.filtered(
            lambda l: l.section == 'material').rate
        with self.assertRaises(UserError):
            estimate.margin_pct = 50
        with self.assertRaises(UserError):
            estimate.action_compute()
        # Historical immutability: master rate changes must not touch it.
        self.paper.printing_estimating_rate = 9999
        self.r_press.run_rate_value = 999999
        self.assertEqual(estimate.option_ids[0].planned_cost, old_cost)
        self.assertEqual(estimate.option_ids[0].line_ids.filtered(
            lambda l: l.section == 'material').rate, old_rate)
        # A new version picks the new rates up.
        action = estimate.action_new_version()
        new_estimate = self.env['printing.estimate'].browse(action['res_id'])
        new_estimate.action_compute()
        new_rate = new_estimate.option_ids[0].line_ids.filtered(
            lambda l: l.section == 'material').rate
        self.assertEqual(new_rate, 9999)
        new_estimate.action_approve()
        self.assertEqual(estimate.state, 'superseded')

    def test_quotation_bridge_and_commitment(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        option = estimate.option_ids.sorted('quantity')[-1]
        option.action_select()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        self.assertTrue(order)
        line = order.order_line
        self.assertEqual(line.product_uom_qty, option.quantity)
        self.assertEqual(line.price_unit, option.price_unit)
        self.assertEqual(line.printing_estimate_option_id, option)
        self.assertAlmostEqual(line.purchase_price, option.unit_cost, places=2)
        # Selection switch while draft re-syncs the line.
        other = estimate.option_ids.sorted('quantity')[0]
        other.action_select()
        self.assertEqual(line.product_uom_qty, other.quantity)
        # Confirmation commits exactly one option and locks the spec.
        order.action_confirm()
        self.assertTrue(other.is_committed)
        self.assertFalse(option.is_committed)
        self.assertEqual(self.spec.state, 'locked')
        with self.assertRaises(UserError):
            other.write({'quantity': 123})
        # Committed estimates cannot be cancelled.
        with self.assertRaises(UserError):
            estimate.action_cancel()

    def test_locked_spec_rejects_changes(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.selected_option_id.action_select()
        estimate.action_generate_quotation()
        estimate.sale_order_id.action_confirm()
        with self.assertRaises(UserError):
            self.spec.title = 'Changed after lock'
        # Line-model bypass attempts (audit finding F-03).
        with self.assertRaises(ValidationError):
            self.spec.component_ids[0].colours_front = 9
        with self.assertRaises(ValidationError):
            self.spec.finishing_ids[0].unlink()
        with self.assertRaises(ValidationError):
            self.spec.quantity_ids[0].quantity = 1

    def test_approved_estimate_lines_and_options_immutable(self):
        """Audit findings F-01/F-02: snapshot rows immutable via ORM/RPC."""
        estimate = self._computed_estimate()
        estimate.action_approve()
        option = estimate.option_ids[0]
        line = option.line_ids[0]
        with self.assertRaises(UserError):
            line.amount = 1
        with self.assertRaises(UserError):
            line.unlink()
        with self.assertRaises(UserError):
            option.unlink()
        with self.assertRaises(UserError):
            estimate.unlink()
        # Selection stays possible pre-commitment (intended flow).
        option.action_select()
        self.assertTrue(option.is_selected)

    def test_committed_sale_line_quantity_guard(self):
        """Audit finding F-04: SOL cannot diverge from committed option."""
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.selected_option_id.action_select()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        order.action_confirm()
        line = order.order_line
        with self.assertRaises(UserError):
            line.product_uom_qty = line.product_uom_qty + 1
        with self.assertRaises(UserError):
            line.price_unit = 1

    def test_no_feasible_route_raises_actionable_error(self):
        board = self.env['product.product'].create({
            'name': 'Huge Board', 'type': 'consu', 'is_storable': True,
            'is_printing_material': True, 'material_type': 'board',
            'sheet_width_mm': 2000, 'sheet_height_mm': 3000,
            'standard_price': 5000,
        })
        self.r_press.write({'max_sheet_width_mm': 720,
                            'max_sheet_height_mm': 1020})
        spec = self.spec.copy()
        spec.component_ids.material_id = board
        estimate = self.env['printing.estimate'].create({'spec_id': spec.id})
        with self.assertRaises(UserError) as error:
            estimate.action_compute()
        self.assertIn('could not build a production route',
                      str(error.exception))
        self.assertIn('sheet-size range', str(error.exception))

    def test_tax_label_rate_amount_consistency(self):
        """Audit §28-§30: the customer-facing tax label (tax GROUP name)
        must agree with the applied rate and amount. Mirrors the demo-seed
        tax configuration mechanism."""
        company = self.env.company
        sale_tax = company.account_sale_tax_id
        purchase_tax = company.account_purchase_tax_id
        taxes = (sale_tax | purchase_tax).filtered(lambda t: t)
        self.assertTrue(sale_tax, "company default sale tax expected")
        # Tax/tax-group names are TRANSLATED fields — the demo seed renames
        # them in every installed language (a stale translation was the
        # root cause of the 'Tax 15%' label showing next to a 10% amount).
        lang_codes = [code for code, _n in
                      self.env['res.lang'].get_installed()]
        for record in list(taxes) + [taxes[0].tax_group_id]:
            for code in lang_codes:
                record.with_context(lang=code).name = 'VAT 10%'
        for tax in taxes:
            tax.amount = 10
        product = self.env['product.product'].create({
            'name': 'Tax Check Product', 'type': 'consu',
            'list_price': 4383000})
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({
                'product_id': product.id, 'product_uom_qty': 1,
                'price_unit': 4383000,
                'tax_ids': [Command.set(sale_tax.ids)]})],
        })
        self.assertAlmostEqual(order.amount_untaxed, 4383000, places=0)
        self.assertAlmostEqual(order.amount_tax, 438300, places=0,
                               msg="10%% of 4,383,000 must be 438,300")
        totals_text = str(order.tax_totals)
        self.assertIn('VAT 10%', totals_text,
                      "customer-facing group label must say VAT 10%")
        self.assertNotIn('15%', totals_text,
                         "no stale 15%% label may remain anywhere in totals")

    def test_excluded_routes_grouped_presentation(self):
        """Audit §25: same machine+reason grouped once across quantities."""
        estimate = self._computed_estimate()
        # Add an incompatible small digital press: skipped for BOTH
        # quantities with an identical reason.
        wc_digital = self.env['mrp.workcenter'].create({
            'name': 'Flow Digital', 'costs_hour': 200000,
            'is_printing_press': True, 'press_is_perfecting': True})
        p_digital = self.env['printing.process'].create({
            'name': 'Flow Digital Print', 'code': 'FLOW_DIGITAL',
            'category': 'printing', 'quantity_basis': 'impression'})
        self.env['printing.process.resource'].create({
            'process_id': p_digital.id, 'resource_type': 'workcenter',
            'workcenter_id': wc_digital.id, 'run_rate_basis': 'per_click',
            'run_rate_value': 1800, 'max_sheet_width_mm': 330,
            'max_sheet_height_mm': 488})
        estimate2 = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id})
        estimate2.action_compute()
        entries = estimate2.skipped_route_data
        self.assertEqual(len(entries), 2, "one entry per quantity")
        self.assertEqual({e['quantity'] for e in entries}, {1000.0, 5000.0})
        html = estimate2.skipped_routes_html
        self.assertEqual(html.count('Flow Digital Print @ Flow Digital'), 1,
                         "identical machine+reason grouped into one card")
        self.assertIn('1,000', html)
        self.assertIn('5,000', html)
        self.assertIn('sheet-size range', html)
        # Selection state presentation
        self.assertEqual(estimate.selected_option_id.selection_state,
                         'selected')
