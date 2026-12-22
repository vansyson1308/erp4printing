# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Shared shop fixture: one press, plates, cutting and an outsourced foil."""
from odoo import Command
from odoo.tests import Form, TransactionCase


class PrintingProductionCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env = cls._get_fixture_env()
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

    @classmethod
    def _get_fixture_env(cls):
        """Hook: environment the whole shop is set up in."""
        return cls.env

    def _quotation(self, quantity=5000, with_foil=False, others=(),
                   currency=None):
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
            'quantity_ids': [Command.create({'quantity': value})
                             for value in (quantity, *others)],
        })
        estimate = self.env['printing.estimate'].create({
            'spec_id': spec.id,
            **({'currency_id': currency.id} if currency else {})})
        estimate.action_compute()
        estimate.action_approve()
        estimate.selected_option_id.action_select()
        estimate.action_generate_quotation()
        return spec, estimate, estimate.sale_order_id

    def _confirmed_job(self, quantity=5000, with_foil=False):
        spec, estimate, order = self._quotation(quantity, with_foil)
        order.action_confirm()
        return spec, estimate, order, self._live_job(estimate)

    def _live_job(self, estimate):
        return self.env['mrp.production'].search([
            ('printing_estimate_option_id', '=',
             estimate.committed_option_id.id),
            ('state', '!=', 'cancel')], limit=1)

    def _split_job(self, job, quantity):
        """Complete `quantity` and return the backorder for the rest."""
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = quantity
        job.move_raw_ids.picked = True
        self.env.flush_all()  # the form is saved before "Produce" is pressed
        wizard = Form.from_action(self.env, job.button_mark_done()).save()
        wizard.action_backorder()
        return job.production_group_id.production_ids - job

    def _close_short(self, job, quantity):
        """Complete `quantity` and give up the rest without a backorder."""
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = quantity
        job.move_raw_ids.picked = True
        self.env.flush_all()
        wizard = Form.from_action(self.env, job.button_mark_done()).save()
        wizard.action_close_mo()

    def _user(self, login, *groups):
        return self.env['res.users'].create({
            'name': login, 'login': login,
            'group_ids': [Command.set([
                self.env.ref(group).id
                for group in ('base.group_user', *groups)])],
        })

    def _operator(self):
        """Press operator: runs jobs, no estimating or sales role."""
        return self._user(
            'prod_operator', 'printing_core.group_printing_production',
            'mrp.group_mrp_user', 'mrp.group_mrp_routings',
            'stock.group_stock_user')
