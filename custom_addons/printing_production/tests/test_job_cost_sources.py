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

    def test_plan_in_another_currency(self):
        """Actual costs are in company currency, so the plan has to be."""
        Production = self.env['mrp.production']
        in_hand, in_hand_margin = Production._overview_in_hand()
        _spec, estimate, order = self._quotation(currency=self.foreign)
        order.action_confirm()
        job = self._live_job(estimate)
        option = estimate.committed_option_id
        self.assertEqual(option.currency_id, self.foreign)
        self.assertGreater(option.planned_cost, 0)
        # 2 PQF are worth 1 in company currency.
        self.assertAlmostEqual(
            job.planned_total_cost, option.planned_cost / 2, delta=1)
        self.assertAlmostEqual(
            job.planned_revenue, option.price_total / 2, delta=1)
        self.assertAlmostEqual(
            sum(row['planned'] for row in job.get_job_cost_rows()),
            option.planned_cost / 2, delta=2)
        after, after_margin = Production._overview_in_hand()
        self.assertAlmostEqual(
            after - in_hand, option.price_total / 2, delta=1)
        self.assertAlmostEqual(
            after_margin - in_hand_margin, option.margin_amount / 2, delta=1)
        # At the rate of the order date: the plan does not move afterwards.
        order.date_order = '2019-06-01 08:00:00'
        self.foreign.rate_ids = [Command.create(
            {'name': '2020-01-01', 'rate': 4.0})]
        self.env.invalidate_all()
        self.assertAlmostEqual(
            job.planned_total_cost, option.planned_cost / 2, delta=1)

    def test_credited_job_is_not_invoiced(self):
        _spec, _estimate, order, job = self._confirmed_job()
        self.assertFalse(job.job_is_invoiced)
        invoice = order._create_invoices()
        self.assertFalse(job.job_is_invoiced, "still a draft")
        invoice.action_post()
        self.assertTrue(job.job_is_invoiced)
        refund = invoice._reverse_moves(
            [{'invoice_date': fields.Date.today()}])
        refund.action_post()
        self.assertAlmostEqual(job.actual_revenue, 0.0, places=2)
        self.assertFalse(job.job_is_invoiced)

    def test_credit_at_another_rate_leaves_nothing(self):
        _spec, _estimate, order, job = self._confirmed_job()
        invoice = order._create_invoices()
        invoice.currency_id = self.foreign
        invoice.action_post()
        self.assertTrue(job.job_is_invoiced)
        refund = invoice._reverse_moves(
            [{'invoice_date': fields.Date.today()}])
        refund.invoice_currency_rate = invoice.invoice_currency_rate * 2
        refund.action_post()
        lines = job.sale_line_id.invoice_lines
        self.assertEqual(len(lines), 2)
        self.assertGreater(
            abs(sum(lines.mapped('balance'))), 1, "residue of the rate")
        self.assertFalse(job.job_is_invoiced)
        self.assertEqual(job.actual_revenue, 0.0)

    def test_price_credit_keeps_the_job_invoiced(self):
        _spec, _estimate, order, job = self._confirmed_job()
        invoice = order._create_invoices()
        invoice.action_post()
        revenue = job.actual_revenue
        refund = invoice._reverse_moves(
            [{'invoice_date': fields.Date.today()}])
        refund.invoice_line_ids.price_unit /= 2
        refund.action_post()
        self.assertTrue(job.job_is_invoiced)
        self.assertAlmostEqual(job.actual_revenue, revenue / 2, delta=1)

    def test_credited_copies_are_not_invoiced(self):
        _spec, _estimate, order, job = self._confirmed_job()
        invoice = order._create_invoices()
        invoice.action_post()
        refund = invoice._reverse_moves(
            [{'invoice_date': fields.Date.today()}])
        refund.invoice_line_ids.quantity = 3000
        refund.action_post()
        self.assertFalse(job.job_is_invoiced)
        self.assertAlmostEqual(
            job.actual_revenue, job.sale_line_id.price_subtotal * 0.4,
            delta=1)

    def test_partly_invoiced_job_has_no_result_yet(self):
        _spec, _estimate, order, job = self._confirmed_job()
        invoice = order._create_invoices()
        invoice.invoice_line_ids.quantity = 2000
        invoice.action_post()
        self.assertAlmostEqual(
            job.actual_revenue, job.sale_line_id.price_subtotal * 0.4,
            delta=1)
        self.assertFalse(job.job_is_invoiced)

    def test_short_delivery_is_invoiced_in_full(self):
        """5,000 made, 4,950 delivered and invoiced, nothing to follow."""
        _spec, _estimate, order, job = self._confirmed_job()
        job.action_approve_artwork()
        job.action_assign()
        job.qty_producing = job.product_qty
        job.move_raw_ids.picked = True
        job.button_mark_done()
        delivery = order.picking_ids.filtered(
            lambda p: p.picking_type_code == 'outgoing')
        delivery.action_assign()
        delivery.move_ids.quantity = 4950
        delivery.move_ids.picked = True
        delivery.with_context(
            skip_backorder=True, picking_ids_not_to_backorder=delivery.ids
        ).button_validate()
        self.assertEqual(delivery.state, 'done')
        self.assertEqual(job.sale_line_id.qty_delivered, 4950)
        invoice = order._create_invoices()
        invoice.invoice_line_ids.quantity = 4950
        invoice.action_post()
        self.assertTrue(job.job_is_invoiced)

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
        self.assertFalse(job.job_is_invoiced)
        self.assertEqual(job.job_invoice_ids, deposit)
        final = order._create_invoices(final=True)
        final.action_post()
        self.assertAlmostEqual(job.actual_revenue, price, delta=1)
        self.assertTrue(job.job_is_invoiced)
        self.assertEqual(job.job_invoice_ids, deposit + final)
