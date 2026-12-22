# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Pricing policies, outdated options, lifecycle guards, rate currencies,
vendor prices, company isolation and quotation versions."""
from datetime import timedelta

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.modules.module import load_script
from odoo.tests import new_test_user, tagged
from odoo.tools.safe_eval import safe_eval

from .common import EstimateCase


@tagged('post_install', '-at_install', 'printing_flow')
class TestEstimatePolicies(EstimateCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.estimator = new_test_user(
            cls.env, 'flow_estimator',
            groups='base.group_user,printing_core.group_printing_estimator,'
                   'sales_team.group_sale_salesman')

    def _catalogue_spec(self, **vals):
        family = self.env['printing.product.family'].create({
            'name': 'Flow Catalogue', 'code': 'FLOWCATALOGUE',
            'has_pages': True, 'has_cover': True})
        return self.env['printing.spec'].create({
            'partner_id': self.partner.id, 'family_id': family.id,
            'title': 'Flow Catalogue Job', 'pages': 32,
            'finished_width_mm': 210, 'finished_height_mm': 297,
            'component_ids': [
                Command.create({'role': role, 'material_id': self.paper.id,
                                'colours_front': 4, 'colours_back': 4})
                for role in ('cover', 'body')],
            'quantity_ids': [Command.create({'quantity': 2000})],
            **vals})

    def _line(self, option, section):
        return option.line_ids.filtered(lambda l: l.section == section)

    # ------------------------------------------------------------------
    # Press forms
    # ------------------------------------------------------------------

    def test_forms_policy_is_snapshotted_from_the_company(self):
        company = self.env.company
        company.printing_count_forms = True
        spec = self._catalogue_spec()
        counted = self.env['printing.estimate'].create({'spec_id': spec.id})
        self.assertTrue(counted.count_forms)
        counted.action_compute()
        company.printing_count_forms = False
        flat = self.env['printing.estimate'].create({'spec_id': spec.id})
        self.assertFalse(flat.count_forms)
        flat.action_compute()
        # Cover form + two body forms, against one set per component.
        self.assertEqual(
            self._line(counted.option_ids, 'prepress').quantity, 24)
        self.assertEqual(self._line(flat.option_ids, 'prepress').quantity, 16)
        self.assertGreater(counted.option_ids.planned_cost,
                           flat.option_ids.planned_cost)
        self.assertTrue(counted.option_ids.calc_trace['count_forms'])
        # A company policy change does not reach existing estimates.
        self.assertFalse(counted.is_outdated)
        self.assertEqual(counted.copy().count_forms, True)

    def test_new_company_counts_forms(self):
        company = self.env['res.company'].create({'name': 'Flow New Company'})
        self.assertTrue(company.printing_count_forms)

    def test_upgrade_keeps_prices(self):
        """Migration: existing companies and estimates stay on the former
        arithmetic, rate cards keep their numbers."""
        estimate = self._computed_estimate()
        other = self.env['res.currency'].create(
            {'name': 'PQX', 'symbol': 'q', 'rounding': 0.01})
        self.r_cut.currency_id = other
        self.env.flush_all()
        self.cr.execute(
            'ALTER TABLE res_company DROP COLUMN printing_count_forms')
        self.cr.execute('ALTER TABLE printing_estimate DROP COLUMN count_forms')
        script = load_script(
            'printing_estimation/migrations/0.2.0/pre-migration.py',
            'printing_estimation_pre_migration_0_2_0')
        with self.assertLogs(script.__name__, 'WARNING'):
            script.migrate(self.cr, '19.0.0.1.1')
        self.env.invalidate_all()
        self.assertFalse(self.env.company.printing_count_forms)
        self.assertFalse(estimate.count_forms)
        self.assertEqual(self.r_cut.currency_id, self.env.company.currency_id)
        self.assertEqual(self.r_cut.setup_cost, 50000)

    def test_upgrade_shares_what_other_companies_used(self):
        """0.1 had no company rules: company B may live on the machines
        and specifications that were entered in company A."""
        other = self.env['res.company'].create({'name': 'Flow Other'})
        own_spec = self.spec.copy()
        unused = self.r_cut.copy({'is_preferred': False})
        self._computed_estimate().company_id = other
        own = self.env['printing.estimate'].create({'spec_id': own_spec.id})
        own.action_compute()
        self.env.flush_all()
        script = load_script(
            'printing_estimation/migrations/0.2.0/pre-migration.py',
            'printing_estimation_pre_migration_0_2_0')
        with self.assertLogs(script.__name__, 'WARNING') as logs:
            script.migrate(self.cr, '19.0.0.1.1')
        self.env.invalidate_all()
        for record in (self.r_press, self.r_plate, self.r_cut, self.spec):
            self.assertFalse(record.company_id, record.display_name)
            self.assertIn(str(record.id), "".join(logs.output))
        for record in (unused, own_spec):
            self.assertEqual(
                record.company_id, self.env.company, record.display_name)

    # ------------------------------------------------------------------
    # Markup and margin
    # ------------------------------------------------------------------

    def test_margin_on_price_is_not_the_markup(self):
        option = self._computed_estimate().option_ids[0]
        self.assertEqual(option.margin_pct, 30)
        self.assertAlmostEqual(option.margin_on_price_pct, 23.1, places=1)

    # ------------------------------------------------------------------
    # Outdated options
    # ------------------------------------------------------------------

    def test_form_highlights_one_step(self):
        """The suggested button follows the state; an outdated estimate must
        not suggest a step that is refused."""
        arch = etree.fromstring(self.env['printing.estimate'].get_view(
            self.env.ref('printing_estimation.printing_estimate_view_form').id,
            'form')['arch'])
        buttons = [button for button in arch.findall('.//header/button')
                   if 'oe_highlight' in button.get('class', '')]

        def suggested(estimate):
            values = {name: bool(estimate[name]) for name in (
                'is_outdated', 'sale_order_id', 'committed_option_id')}
            values['state'] = estimate.state
            return [button.get('name') for button in buttons
                    if not safe_eval(button.get('invisible'), values)]
        estimate = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id})
        self.assertEqual(suggested(estimate), ['action_compute'])
        estimate.action_compute()
        self.assertEqual(suggested(estimate), ['action_approve'])
        estimate.margin_pct = 45
        self.assertEqual(suggested(estimate), ['action_compute'])
        estimate.action_compute()
        estimate.action_approve()
        self.assertEqual(suggested(estimate), ['action_generate_quotation'])
        self.spec.bleed_mm += 1
        self.assertEqual(suggested(estimate), ['action_new_version'])
        self.spec.bleed_mm -= 1
        estimate.action_generate_quotation()
        self.assertEqual(suggested(estimate), ['action_view_sale_order'])

    def test_policy_change_after_compute_blocks_approval(self):
        estimate = self._computed_estimate()
        self.assertFalse(estimate.is_outdated)
        self.assertFalse(estimate.compute_warning)
        estimate.margin_pct = 50
        self.assertTrue(estimate.is_outdated)
        self.assertIn('Compute the options again', estimate.compute_warning)
        with self.assertRaises(UserError):
            estimate.action_approve()
        estimate.action_compute()
        self.assertFalse(estimate.is_outdated)
        estimate.action_approve()
        self.assertEqual(estimate.option_ids[0].margin_pct, 50)

    def test_spec_change_after_approval_blocks_quotation_and_order(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        component = self.spec.component_ids
        component.colours_back = 0
        self.assertTrue(estimate.is_outdated)
        with self.assertRaises(UserError):
            estimate.action_generate_quotation()
        # Undoing the change is a valid way out.
        component.colours_back = 4
        self.assertFalse(estimate.is_outdated)
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        self.spec.quantity_ids[0].quantity = 1234
        with self.assertRaises(UserError):
            order.action_confirm()
        self.assertEqual(order.state, 'draft')
        self.assertFalse(estimate.committed_option_id)

    def test_every_priced_input_is_watched(self):
        estimate = self._computed_estimate()
        changes = [
            (self.spec, 'finished_width_mm', 150),
            (self.spec, 'open_width_mm', 300),
            (self.spec, 'bleed_mm', 5),
            (self.spec.component_ids, 'colours_front', 1),
            (self.spec.component_ids, 'material_id', self.paper.copy().id),
            (self.spec.finishing_ids, 'apply_to', 'body_only'),
            (estimate, 'overhead_pct', 12),
            (estimate, 'cost_basis', 'standard_cost'),
            (estimate, 'count_forms', not estimate.count_forms),
        ]
        for record, name, value in changes:
            before = record[name]
            record[name] = value
            self.assertTrue(estimate.is_outdated, name)
            record[name] = before
            self.assertFalse(estimate.is_outdated, name)
        # Texts and master-data rates are not priced inputs.
        self.spec.notes = 'Call before delivery'
        self.paper.printing_estimating_rate = 9999
        self.r_press.run_rate_value = 1
        self.assertFalse(estimate.is_outdated)

    def test_estimate_without_fingerprint_keeps_working(self):
        """Estimates computed before the upgrade."""
        estimate = self._computed_estimate()
        estimate.input_fingerprint = False
        self.spec.component_ids.colours_back = 0
        self.assertFalse(estimate.is_outdated)
        estimate.action_approve()
        estimate.action_generate_quotation()
        estimate.sale_order_id.action_confirm()
        self.assertTrue(estimate.committed_option_id)

    def test_fingerprint_survives_a_reload(self):
        """Lines created out of sequence are read back in another order."""
        self.spec.finishing_ids = [Command.create({
            'process_id': self.p_cut.id, 'sequence': 1})]
        estimate = self._computed_estimate()
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertFalse(estimate.is_outdated)

    def test_material_without_cost_is_reported(self):
        self.paper.write({'printing_estimating_rate': 0,
                          'standard_price': 0})
        estimate = self._computed_estimate()
        self.assertIn(self.paper.name, estimate.compute_warning)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def test_state_moves_only_through_methods(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        for user in (self.env.user, self.estimator):
            record = estimate.with_user(user)
            for state in ('draft', 'computed', 'superseded'):
                with self.assertRaises(UserError):
                    record.write({'state': state})
            # A guessed context key is no proof.
            with self.assertRaises(UserError):
                record.with_context(printing_transition=True).write(
                    {'state': 'draft'})
        self.assertEqual(estimate.state, 'approved')
        with self.assertRaises(UserError):
            self.env['printing.estimate'].create(
                {'spec_id': self.spec.id, 'state': 'approved'})
        with self.assertRaises(UserError):
            self.env['printing.estimate'].with_context(
                default_state='approved').create({'spec_id': self.spec.id})

    def test_estimator_drives_the_lifecycle_with_the_buttons(self):
        estimate = self.env['printing.estimate'].with_user(
            self.estimator).create({'spec_id': self.spec.id})
        estimate.action_compute()
        estimate.action_approve()
        self.assertEqual(estimate.state, 'approved')
        estimate.action_cancel()
        self.assertEqual(estimate.state, 'cancelled')
        with self.assertRaises(UserError):
            estimate.action_approve()

    def test_reader_cannot_use_the_buttons(self):
        reader = new_test_user(
            self.env, 'flow_reader',
            groups='base.group_user,printing_core.group_printing_user')
        estimate = self._computed_estimate()
        with self.assertRaises(AccessError):
            estimate.with_user(reader).action_approve()

    def test_costs_are_for_estimators(self):
        """A press operator reads specifications, never prices or costs."""
        reader = new_test_user(
            self.env, 'flow_operator',
            groups='base.group_user,printing_core.group_printing_production')
        estimate = self._computed_estimate()
        for record in (estimate, estimate.option_ids,
                       estimate.option_ids.line_ids):
            record.with_user(self.estimator).check_access('read')
            with self.assertRaises(AccessError):
                record.with_user(reader).check_access('read')
        self.spec.with_user(reader).check_access('read')

    def test_spec_state_moves_only_through_methods(self):
        with self.assertRaises(UserError):
            self.spec.state = 'complete'
        self.spec.action_mark_complete()
        self.assertEqual(self.spec.state, 'complete')
        self.spec.action_reset_draft()
        self.assertEqual(self.spec.state, 'draft')
        self.spec.action_lock()
        with self.assertRaises(UserError):
            self.spec.write({'state': 'draft'})

    def test_protected_estimate_takes_no_new_options_or_lines(self):
        approved = self._computed_estimate()
        approved.action_approve()
        other = self._computed_estimate()
        with self.assertRaises(UserError):
            self.env['printing.estimate.option'].create({
                'estimate_id': approved.id, 'quantity': 1,
                'route_name': 'Invented'})
        with self.assertRaises(UserError):
            other.option_ids[0].estimate_id = approved
        with self.assertRaises(UserError):
            other.option_ids[0].line_ids[0].option_id = approved.option_ids[0]
        with self.assertRaises(UserError):
            approved.option_ids[0].line_ids[0].with_context(
                printing_engine_persist=True).amount = 1
        with self.assertRaises(UserError):
            other.option_ids[0].is_committed = True

    # ------------------------------------------------------------------
    # Selection
    # ------------------------------------------------------------------

    def test_computing_again_keeps_the_chosen_quantity(self):
        estimate = self._computed_estimate()
        self.assertEqual(estimate.selected_option_id.quantity, 1000)
        estimate.option_ids.filtered(
            lambda o: o.quantity == 5000).action_select()
        estimate.margin_pct = 35
        estimate.action_compute()
        self.assertEqual(estimate.selected_option_id.quantity, 5000)
        self.assertEqual(len(estimate.option_ids.filtered('is_selected')), 1)

    # ------------------------------------------------------------------
    # Rates
    # ------------------------------------------------------------------

    def test_rate_card_in_another_currency_is_converted(self):
        currency = self.env['res.currency'].create(
            {'name': 'PQX', 'symbol': 'q', 'rounding': 0.01})
        self.r_cut.currency_id = currency
        estimate = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id})
        with self.assertRaises(UserError) as error:
            estimate.action_compute()
        self.assertIn('PQX', str(error.exception))
        # Half a PQX per company unit: 1 PQX is worth 2.
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'rate': 0.5, 'name': '2020-01-01',
            'company_id': self.env.company.root_id.id})
        estimate.action_compute()
        line = self._line(estimate.option_ids[0], 'finishing')
        self.assertAlmostEqual(line.rate, 60)
        self.assertAlmostEqual(line.amount, 100000 + line.quantity * 60)

    def test_quotation_in_another_currency(self):
        currency = self.env['res.currency'].create({
            'name': 'PQX', 'symbol': 'q', 'rounding': 0.01})
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'rate': 0.5, 'name': '2020-01-01',
            'company_id': self.env.company.root_id.id})
        estimate = self._computed_estimate()
        option = estimate.selected_option_id
        amounts = option._sale_line_amounts(currency)
        self.assertAlmostEqual(
            amounts['price_unit'], option.price_unit * 0.5, places=2)
        self.assertEqual(
            option._sale_line_amounts()['price_unit'], option.price_unit)

    def test_quotation_currency_needs_a_rate(self):
        currency = self.env['res.currency'].create({
            'name': 'PQX', 'symbol': 'q', 'rounding': 0.01})
        option = self._computed_estimate().selected_option_id
        with self.assertRaises(UserError) as error:
            option._sale_line_amounts(currency)
        self.assertIn('PQX', str(error.exception))

    def test_supplier_rate_uses_the_valid_vendor_price(self):
        today = fields.Date.today()
        vendor = self.env['res.partner'].create({'name': 'Flow Paper Mill'})
        template = self.paper.product_tmpl_id
        self.env['product.supplierinfo'].create([
            # Listed first, but expired.
            {'partner_id': vendor.id, 'product_tmpl_id': template.id,
             'sequence': 1, 'price': 500,
             'date_end': today - timedelta(days=1)},
            {'partner_id': vendor.id, 'product_tmpl_id': template.id,
             'sequence': 2, 'price': 1800},
            {'partner_id': vendor.id, 'product_tmpl_id': template.id,
             'sequence': 3, 'price': 1600, 'min_qty': 400},
        ])
        estimate = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id, 'cost_basis': 'supplier_rate'})
        estimate.action_compute()
        small, large = (self._line(option, 'material')
                        for option in estimate.option_ids.sorted('quantity'))
        self.assertLess(small.quantity, 400)
        self.assertGreaterEqual(large.quantity, 400)
        self.assertEqual((small.rate, large.rate), (1800, 1600))
        self.assertEqual(small.rate_source, 'supplier:Flow Paper Mill')
        self.assertEqual(small.rate_source_display,
                         'Vendor price: Flow Paper Mill')

    def test_supplier_minimum_above_the_need(self):
        vendor = self.env['res.partner'].create({'name': 'Flow Paper Mill'})
        self.env['product.supplierinfo'].create({
            'partner_id': vendor.id, 'price': 1500, 'min_qty': 100000,
            'product_tmpl_id': self.paper.product_tmpl_id.id})
        estimate = self.env['printing.estimate'].create(
            {'spec_id': self.spec.id, 'cost_basis': 'supplier_rate'})
        estimate.action_compute()
        line = self._line(estimate.option_ids[0], 'material')
        self.assertEqual(line.rate, 1500)
        self.assertIn('min 100000', line.rate_source)
        self.assertEqual(
            line.rate_source_display,
            'Vendor price: Flow Paper Mill (minimum quantity 100,000)')

    def test_hourly_rate_needs_a_speed(self):
        with self.assertRaises(UserError):
            self.r_cut.write({'run_rate_basis': 'per_hour',
                              'run_speed_per_hour': 0})

    # ------------------------------------------------------------------
    # Finishing candidates and texts
    # ------------------------------------------------------------------

    def test_finishing_falls_back_to_a_machine_that_takes_the_sheet(self):
        self.r_cut.write({'max_sheet_width_mm': 520,
                          'max_sheet_height_mm': 720})
        larger = self.r_cut.copy({'max_sheet_width_mm': 0,
                                  'max_sheet_height_mm': 0,
                                  'is_preferred': False})
        estimate = self._computed_estimate()
        self.assertEqual(
            estimate.option_ids.line_ids.filtered(
                lambda l: l.section == 'finishing').resource_id, larger)
        self.assertIn('is used instead', estimate.skipped_routes_html)

    def test_cost_line_texts(self):
        estimate = self._computed_estimate()
        line = self._line(estimate.option_ids[0], 'finishing')
        self.assertIn('Flow Cut', line.name)
        self.assertIn('50,000 setup', line.description)
        self.assertEqual(line.uom_display, 'sheets')
        self.assertEqual(line.rate_source_display, 'Rate card, per sheet')
        # Rows stored before the descriptions were structured.
        line.write({'description_data': False, 'name': 'Old text',
                    'uom_label': 'reams', 'rate_source': 'legacy'})
        self.assertEqual(line.description, 'Old text')
        self.assertEqual(line.uom_display, 'reams')
        self.assertEqual(line.rate_source_display, 'legacy')

    def test_breakdown_report_reads_like_the_screen(self):
        estimate = self._computed_estimate()
        content = self.env['ir.actions.report']._render_qweb_html(
            'printing_estimation.report_printing_estimate',
            estimate.ids)[0].decode()
        self.assertIn('50,000 setup', content)
        self.assertIn('Rate card, per sheet', content)
        self.assertNotIn('resource:per_sheet', content)
        self.assertIn('% markup', content)
        self.assertIn('23.1', content)
        self.assertNotIn('% margin)', content)

    def test_large_quantity_is_written_out(self):
        self.spec.quantity_ids[1].quantity = 1234567
        self.r_press.copy({'max_sheet_width_mm': 330,
                           'max_sheet_height_mm': 488})
        estimate = self._computed_estimate()
        self.assertIn('1,234,567', estimate.skipped_routes)
        self.assertNotIn('e+06', estimate.skipped_routes)
        lang = self.env['res.lang']._activate_lang('vi_VN')
        option = estimate.option_ids.filtered(
            lambda o: o.quantity == 1234567)[:1]
        self.assertIn('1,234,567', option.display_name)
        self.assertIn(
            '1.234.567', option.with_context(lang=lang.code).display_name)

    def test_specification_is_found_by_title_and_customer(self):
        Spec = self.env['printing.spec']
        for text in ('Flow Flyer Job', 'Flow Customer', self.spec.name):
            self.assertIn(self.spec.id,
                          [found for found, _name in Spec.name_search(text)])
        self.assertIn('Flow Flyer Job', self.spec.display_name)

    def test_excluded_route_stored_without_message(self):
        estimate = self._computed_estimate()
        estimate.skipped_route_data = [{
            'resource': 'Old Press', 'process': 'Offset', 'quantity': 1000,
            'reason': 'Old reason'}]
        self.assertIn('Old reason', estimate.skipped_routes_html)

    def test_sheet_fits_turned(self):
        self.r_press.write({'max_sheet_width_mm': 1020,
                            'max_sheet_height_mm': 720})
        self.assertTrue(self.r_press.sheet_fits(650, 920))
        self.assertFalse(self.r_press.sheet_fits(800, 920))
        self.assertTrue(self._computed_estimate().option_ids)

    # ------------------------------------------------------------------
    # Companies
    # ------------------------------------------------------------------

    def test_other_company_machines_are_not_offered(self):
        other = self.env['res.company'].create({'name': 'Flow Other'})
        self.r_press.copy({'company_id': other.id})
        cheap_cutter = self.r_cut.copy({'company_id': other.id})
        self.r_cut.is_preferred = False
        estimate = self._computed_estimate()
        self.assertEqual(estimate.option_ids.printing_resource_id,
                         self.r_press)
        self.assertNotIn(cheap_cutter,
                         estimate.option_ids.line_ids.resource_id)

    def test_company_isolation(self):
        other = self.env['res.company'].create({'name': 'Flow Other'})
        estimate = self._computed_estimate()
        records = [estimate, estimate.option_ids, estimate.option_ids.line_ids,
                   self.spec, self.spec.component_ids, self.spec.finishing_ids,
                   self.spec.quantity_ids, self.r_press]
        for record in records:
            record.with_user(self.estimator).check_access('read')
        estimate.company_id = other
        self.spec.company_id = other
        self.r_press.company_id = other
        for record in records:
            with self.assertRaises(AccessError):
                record.with_user(self.estimator).check_access('read')

    def test_estimate_belongs_to_the_company_of_the_specification(self):
        other = self.env['res.company'].create(
            {'name': 'Flow Other', 'printing_default_margin_pct': 41})
        self.env.user.company_ids += other
        self.spec.company_id = other
        action = self.spec.action_new_estimate()
        estimate = self.env['printing.estimate'].browse(action['res_id'])
        self.assertEqual(estimate.company_id, other)
        self.assertEqual(estimate.margin_pct, 41)

    # ------------------------------------------------------------------
    # Quotations
    # ------------------------------------------------------------------

    def _new_version(self, estimate, **vals):
        action = estimate.action_new_version()
        version = self.env['printing.estimate'].browse(action['res_id'])
        version.write(vals)
        version.action_compute()
        version.action_approve()
        return version

    def test_new_version_takes_over_the_open_quotation(self):
        first = self._computed_estimate()
        first.action_approve()
        first.option_ids.filtered(
            lambda o: o.quantity == 5000).action_select()
        first.action_generate_quotation()
        order = first.sale_order_id
        order.write({'state': 'sent'})
        second = self._new_version(first, margin_pct=45)
        # The quantity chosen on the first version carries over.
        self.assertEqual(second.selected_option_id.quantity, 5000)
        second.action_generate_quotation()
        self.assertEqual(second.sale_order_id, order)
        self.assertEqual(len(order.order_line), 1)
        line = order.order_line
        self.assertEqual(line.printing_estimate_id, second)
        self.assertEqual(line.price_unit, second.selected_option_id.price_unit)
        self.assertFalse(first.option_ids.sale_line_id)
        # The customer has not seen the new price yet.
        self.assertEqual(order.state, 'draft')
        self.assertEqual(self.env['sale.order'].search_count(
            [('partner_id', '=', self.partner.id)]), 1)
        # After confirmation a further version is a new offer.
        order.action_confirm()
        third = self._new_version(second, margin_pct=20)
        third.action_generate_quotation()
        self.assertNotEqual(third.sale_order_id, order)
        self.assertEqual(line.printing_estimate_id, second)

    def test_cancelled_quotation_can_be_generated_again(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        order.write({'state': 'cancel'})
        estimate.action_generate_quotation()
        self.assertNotEqual(estimate.sale_order_id, order)
        self.assertEqual(estimate.sale_order_id.state, 'draft')

    def test_order_must_match_the_priced_quantity(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        order.order_line.product_uom_qty = 7000
        with self.assertRaises(UserError):
            order.action_confirm()
        # Selecting the option puts the priced quantity back.
        estimate.selected_option_id.action_select()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_order_of_a_cancelled_estimate_cannot_be_confirmed(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.action_generate_quotation()
        estimate.action_cancel()
        with self.assertRaises(UserError):
            estimate.sale_order_id.action_confirm()
        public = self.env.ref('base.public_user')
        message = estimate.sale_order_id.with_user(
            public).sudo()._confirmation_error_message()
        self.assertNotIn(estimate.name, message)

    # ------------------------------------------------------------------
    # Specification checks
    # ------------------------------------------------------------------

    def test_impossible_specifications_cannot_be_completed(self):
        catalogue = self._catalogue_spec()
        catalogue.action_mark_complete()
        twice = [Command.create({'quantity': 1000}) for _i in range(2)]
        for template, vals, problem in (
                (catalogue, {'pages': 33}, 'a leaf has two pages'),
                (self.spec, {'open_width_mm': 42}, 'open size is smaller'),
                (self.spec, {'bleed_mm': -3}, 'bleed'),
                (self.spec, {'quantity_ids': twice}, 'entered twice')):
            spec = template.copy()
            spec.write(vals)
            with self.assertRaises(UserError) as error:
                spec.action_mark_complete()
            self.assertIn(problem, str(error.exception))

    def test_component_roles_must_fit_the_family(self):
        spec = self.spec.copy()
        spec.component_ids.role = 'cover'
        with self.assertRaises(UserError) as error:
            spec.action_mark_complete()
        self.assertIn('no separate cover', str(error.exception))
        spec = self.spec.copy()
        spec.finishing_ids.apply_to = 'cover_only'
        with self.assertRaises(UserError) as error:
            spec.action_mark_complete()
        self.assertIn('cover only', str(error.exception))
        spec = self._catalogue_spec()
        spec.component_ids.filtered(lambda c: c.role == 'body').unlink()
        with self.assertRaises(UserError) as error:
            spec.action_mark_complete()
        self.assertIn('needs a body component', str(error.exception))

    def test_page_count_that_cannot_be_stitched_is_a_warning(self):
        spec = self._catalogue_spec(pages=30)
        self.assertIn('32', spec._onchange_pages()['warning']['message'])
        spec.action_mark_complete()
        self.assertEqual(spec.state, 'complete')
        spec.pages = 32
        self.assertFalse(spec._onchange_pages())

    def test_summary_ignores_pages_of_a_flat_family(self):
        self.spec.pages = 32
        self.assertNotIn('32', self.spec.summary)
