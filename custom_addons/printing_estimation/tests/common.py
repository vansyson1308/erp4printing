# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Shared fixtures: one offset press, plates, a cutter and a flyer."""
from odoo import Command
from odoo.tests import TransactionCase


class EstimateCase(TransactionCase):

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
