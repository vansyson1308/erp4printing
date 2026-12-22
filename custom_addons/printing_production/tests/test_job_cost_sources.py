# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import Command, fields
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobCostSources(PrintingProductionCommon):
    """Vendor cost and waste of a job, from the documents that carry them."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.foreign = cls.env['res.currency'].create({
            'name': 'PQF', 'symbol': 'PQF', 'rounding': 0.01,
            'rate_ids': [Command.create({'name': '2000-01-01', 'rate': 2.0})],
        })

    def _outsourced_job(self):
        _spec, _estimate, _order, job = self._confirmed_job(with_foil=True)
        order = job.outsource_po_line_ids.order_id
        order.button_confirm()
        return job, order, sum(job.outsource_po_line_ids.mapped(
            'price_subtotal'))

    def _bill(self, order):
        before = order.invoice_ids
        order.action_create_invoice()
        bill = order.invoice_ids - before
        bill.invoice_date = fields.Date.today()
        return bill

    def test_credit_note_lowers_the_cost(self):
        job, order, amount = self._outsourced_job()
        bill = self._bill(order)
        bill.action_post()
        self.assertAlmostEqual(job.actual_outsource_cost, amount, delta=1)
        refund = bill._reverse_moves([{'invoice_date': fields.Date.today()}])
        refund.invoice_line_ids.price_unit = (
            bill.invoice_line_ids.price_unit / 2)
        refund.action_post()
        self.assertAlmostEqual(job.actual_outsource_cost, amount / 2, delta=1)

    def test_partial_bill_keeps_the_open_rest(self):
        job, order, amount = self._outsourced_job()
        bill = self._bill(order)
        line = bill.invoice_line_ids
        line.quantity = order.order_line.product_qty * 0.4
        bill.action_post()
        self.assertAlmostEqual(job.actual_outsource_cost, amount, delta=1)

    def test_fully_billed_at_another_price(self):
        job, order, amount = self._outsourced_job()
        bill = self._bill(order)
        bill.invoice_line_ids.price_unit *= 1.5
        bill.action_post()
        self.assertAlmostEqual(
            job.actual_outsource_cost, amount * 1.5, delta=1)

    def test_foreign_currency_vendor(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'currency_id': self.foreign.id,
            'order_line': [Command.create({
                'product_id': self.foil_service.id,
                'product_qty': 1.0, 'price_unit': 2000.0,
                'tax_ids': [Command.clear()],
                'printing_job_id': job.id})],
        })
        self.assertEqual(job.actual_outsource_cost, 0.0)
        order.button_confirm()
        self.assertNotEqual(order.currency_rate, 1.0)
        expected = 2000.0 / order.currency_rate
        self.assertAlmostEqual(job.actual_outsource_cost, expected, delta=1)
        self._bill(order).action_post()
        self.assertAlmostEqual(job.actual_outsource_cost, expected, delta=1)

    def test_generated_order_is_in_rate_card_currency(self):
        self.vendor.property_purchase_currency_id = self.foreign
        _spec, estimate, _order, job = self._confirmed_job(with_foil=True)
        order = job.outsource_po_line_ids.order_id
        self.assertEqual(order.currency_id, estimate.currency_id)
        self.assertEqual(
            order.order_line.tax_ids, self.foil_service.supplier_taxes_id)

    def test_scrapped_finished_goods_are_not_paid_twice(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = job.product_qty
        job.move_raw_ids.picked = True
        job.button_mark_done()
        before = job.actual_total_cost
        scrap = self.env['stock.scrap'].create({
            'product_id': job.product_id.id,
            'scrap_qty': 100.0,
            'product_uom_id': job.product_uom_id.id,
            'production_id': job.id,
        })
        scrap.do_scrap()
        self.assertEqual(scrap.state, 'done')
        self.assertEqual(job.actual_waste_cost, 0.0)
        self.assertAlmostEqual(job.actual_total_cost, before, delta=1)

    def test_down_payment_is_revenue_until_deducted(self):
        _spec, _estimate, order, job = self._confirmed_job()
        price = job.sale_line_id.price_subtotal
        # Second line: only the share of this job belongs to it.
        order.order_line = [Command.create({
            'product_id': self.foil_service.id, 'name': 'Design work',
            'product_uom_qty': 1.0, 'price_unit': price / 4})]
        self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=order.ids).create({
                'advance_payment_method': 'percentage', 'amount': 30.0,
            }).create_invoices()
        deposit = order.invoice_ids
        self.assertEqual(job.actual_revenue, 0.0, "still a draft")
        deposit.action_post()
        self.assertAlmostEqual(job.actual_revenue, price * 0.3, delta=1)
        self.assertEqual(job.job_invoice_ids, deposit)
        final = order._create_invoices(final=True)
        final.action_post()
        self.assertAlmostEqual(job.actual_revenue, price, delta=1)
        self.assertEqual(job.job_invoice_ids, deposit + final)
