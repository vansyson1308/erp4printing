# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestSalesperson(PrintingProductionCommon):
    """Orders are confirmed and cancelled by people without any purchase,
    stock or manufacturing role."""

    def setUp(self):
        super().setUp()
        self.sales = self._user(
            'shop_sales', 'printing_core.group_printing_estimator',
            'sales_team.group_sale_salesman_all_leads')
        self.assertFalse(
            self.sales.has_group('purchase.group_purchase_user'))

    def test_confirms_an_order_with_outsourced_work(self):
        _spec, estimate, order = self._quotation(with_foil=True)
        order.with_user(self.sales).action_confirm()
        purchase = self._live_job(estimate).outsource_po_line_ids.order_id
        self.assertEqual(purchase.partner_id, self.vendor)
        self.assertEqual(purchase.state, 'draft')
        self.assertEqual(
            purchase.order_line.tax_ids, self.foil_service.supplier_taxes_id)

    def test_plain_salesperson_confirms_a_print_order(self):
        """Without any printing role: estimates stay closed, the job is
        created all the same."""
        seller = self._user(
            'plain_seller', 'sales_team.group_sale_salesman_all_leads')
        _spec, estimate, order = self._quotation(with_foil=True)
        self.env.flush_all()
        self.env.invalidate_all()
        order.with_user(seller).action_confirm()
        job = self._live_job(estimate)
        self.assertEqual(job.state, 'confirmed')
        self.assertTrue(job.move_raw_ids)
        self.assertEqual(
            job.outsource_po_line_ids.order_id.partner_id, self.vendor)
        # The salesperson stays the author of what happened.
        self.assertIn(seller.partner_id, job.message_ids.author_id)
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            estimate.option_ids.with_user(seller).read(['planned_cost'])

    def test_cancels_an_order_with_its_job(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        order.with_user(self.sales).action_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(job.state, 'cancel')
        self.assertEqual(
            job.outsource_po_line_ids.order_id.state, 'cancel')
        self.assertEqual(set(order.picking_ids.mapped('state')), {'cancel'})

    def test_cancels_an_order_without_print_job(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'order_line': [Command.create({
                'product_id': self.paper.id, 'product_uom_qty': 10})],
        })
        order.action_confirm()
        self.assertTrue(order.picking_ids)
        order.with_user(self.sales).action_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(set(order.picking_ids.mapped('state')), {'cancel'})
