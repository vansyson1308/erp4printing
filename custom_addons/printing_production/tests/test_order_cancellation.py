# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestOrderCancellation(PrintingProductionCommon):

    def test_cancel_stops_waiting_job_and_vendor_request(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        purchase = job.outsource_po_line_ids.order_id
        self.assertEqual(purchase.state, 'draft')
        order.action_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(job.state, 'cancel')
        self.assertEqual(purchase.state, 'cancel')
        self.assertFalse(job.bom_id.active)

    def test_confirmed_vendor_order_is_left_to_purchasing(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        purchase = job.outsource_po_line_ids.order_id
        purchase.button_confirm()
        self.assertFalse(purchase.activity_ids)
        order.action_cancel()
        self.assertEqual(job.state, 'cancel')
        self.assertEqual(purchase.state, 'purchase')
        self.assertIn(job.job_code, purchase.activity_ids.note)

    def test_purchasing_is_asked_not_the_salesperson(self):
        sales = self._user(
            'asking_sales', 'printing_core.group_printing_estimator',
            'sales_team.group_sale_salesman_all_leads')
        buyer = self._user('foil_buyer', 'purchase.group_purchase_user')
        orders = {}
        for name, user in (('none', False), ('buyer', buyer)):
            self.vendor.buyer_id = user
            _spec, estimate, order = self._quotation(with_foil=True)
            order.with_user(sales).action_confirm()
            purchase = self._live_job(estimate).outsource_po_line_ids.order_id
            self.assertEqual(purchase.user_id, user or sales.browse())
            purchase.button_confirm()
            order.with_user(sales).action_cancel()
            orders[name] = purchase
        self.assertEqual(orders['buyer'].activity_ids.user_id, buyer)
        asked = orders['none'].activity_ids.user_id
        self.assertNotEqual(asked, sales)
        self.assertTrue(asked.has_group('purchase.group_purchase_user'))

    def test_shared_vendor_request_keeps_other_work(self):
        _spec, _estimate, order, job = self._confirmed_job(with_foil=True)
        purchase = job.outsource_po_line_ids.order_id
        purchase.order_line = [Command.create({
            'product_id': self.foil_service.id, 'name': 'Other foil',
            'product_qty': 1.0, 'price_unit': 10.0})]
        order.action_cancel()
        self.assertEqual(purchase.state, 'draft')
        self.assertEqual(purchase.order_line.mapped('name'), ['Other foil'])

    def test_job_on_the_press_blocks_the_order(self):
        _spec, _estimate, order, job = self._confirmed_job()
        job.action_approve_artwork()
        job.action_assign()
        job.workorder_ids.sorted('id')[0].button_start()
        with self.assertRaisesRegex(UserError, 'already in production'):
            order.action_cancel()
        self.assertEqual(order.state, 'sale')
        self.assertEqual(job.state, 'progress')
        # Production decides, then the order can go.
        job.action_cancel()
        order.action_cancel()
        self.assertEqual(order.state, 'cancel')

    def test_reconfirmed_order_gets_a_fresh_job(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        option = estimate.committed_option_id
        self.assertEqual(order.printing_job_count, 1)
        order.action_cancel()
        order.action_draft()
        order.action_confirm()
        fresh = self._live_job(estimate)
        self.assertTrue(fresh)
        self.assertNotEqual(fresh, job)
        self.assertNotEqual(fresh.job_code, job.job_code)
        self.assertEqual(fresh.state, 'confirmed')
        self.assertTrue(fresh.bom_id.active)
        self.assertNotEqual(fresh.bom_id, job.bom_id)
        self.assertEqual(
            fresh.outsource_po_line_ids.order_id.state, 'draft')
        self.assertEqual(order.printing_job_ids, job + fresh)
        # The commitment counts once, on the job that is alive.
        self.assertAlmostEqual(
            fresh.planned_total_cost, option.planned_cost, delta=1)
        self.assertEqual(job.planned_total_cost, 0.0)

    def test_reconfirmed_order_reuses_confirmed_vendor_order(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        purchase = job.outsource_po_line_ids.order_id
        purchase.button_confirm()
        amount = job.actual_outsource_cost
        self.assertGreater(amount, 0)
        order.action_cancel()
        self.assertTrue(purchase.activity_ids)
        order.action_draft()
        order.action_confirm()
        fresh = self._live_job(estimate)
        self.assertEqual(fresh.outsource_po_line_ids.order_id, purchase)
        self.assertEqual(self.env['purchase.order'].search_count(
            [('partner_id', '=', self.vendor.id)]), 1)
        purchase.invalidate_recordset(['activity_ids'])
        self.assertFalse(purchase.activity_ids, "nothing left to cancel")
        self.assertAlmostEqual(fresh.actual_outsource_cost, amount, delta=1)
        # The order names the job the goods have to go to.
        line = fresh.outsource_po_line_ids
        self.assertIn(f'[{fresh.job_code}]', line.name)
        self.assertNotIn(job.job_code, line.name)
        self.assertEqual(purchase.origin, fresh.job_code)

    def _reconfirm(self, order):
        order.action_cancel()
        order.action_draft()
        order.action_confirm()

    def _check_requested_again(self, estimate, job, line):
        """The old line stays with the job that used it."""
        fresh = self._live_job(estimate)
        self.assertEqual(line.printing_job_id, job)
        self.assertIn(job.job_code, line.name)
        request = fresh.outsource_po_line_ids
        self.assertEqual(len(request), 1)
        self.assertNotEqual(request.order_id, line.order_id)
        self.assertEqual(request.order_id.state, 'draft')
        self.assertEqual(request.product_qty, line.product_qty)
        self.assertIn(line.order_id.name,
                      ' '.join(fresh.message_ids.mapped('body')))

    def test_received_vendor_work_is_requested_again(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        line = job.outsource_po_line_ids
        line.order_id.button_confirm()
        line.qty_received = line.product_qty
        self._reconfirm(order)
        self._check_requested_again(estimate, job, line)

    def test_billed_vendor_work_is_requested_again(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        line = job.outsource_po_line_ids
        line.order_id.button_confirm()
        line.order_id.action_create_invoice()
        bill = line.order_id.invoice_ids
        bill.invoice_date = fields.Date.today()
        bill.action_post()
        self.assertGreater(line.qty_invoiced, 0)
        self._reconfirm(order)
        self._check_requested_again(estimate, job, line)

    def test_reconfirmed_order_produces_the_cancelled_rest(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        option = estimate.committed_option_id
        purchase = job.outsource_po_line_ids.order_id
        purchase.button_confirm()
        sheets = job.move_raw_ids.product_uom_qty
        backorder = self._split_job(job, 2000)
        self._reconfirm(order)
        self.assertEqual((job + backorder).mapped('state'),
                         ['done', 'cancel'])
        rest = option.printing_job_ids - job - backorder
        self.assertEqual(len(rest), 1)
        self.assertEqual(rest.product_qty, 3000)
        self.assertEqual(rest.state, 'confirmed')
        self.assertNotEqual(rest.job_code, job.job_code)
        self.assertAlmostEqual(
            rest.move_raw_ids.product_uom_qty, sheets * 0.6, delta=1)
        self.assertIn('3,000 of 5,000',
                      ' '.join(rest.message_ids.mapped('body')))
        # Together the two parts are the job that was sold.
        parts = job + rest
        self.assertFalse(parts.filtered('job_short_quantity'))
        self.assertAlmostEqual(
            sum(parts.mapped('planned_total_cost')), option.planned_cost,
            delta=1)
        # The vendor was asked for the whole order once.
        self.assertEqual(self.env['purchase.order'].search(
            [('partner_id', '=', self.vendor.id)]), purchase)
        self.assertEqual(purchase.order_line.printing_job_id, job)

    def test_rest_of_a_job_asks_the_vendor_for_its_own_copies(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        request = job.outsource_po_line_ids
        backorder = self._split_job(job, 2000)
        request.order_id.button_cancel()
        self._reconfirm(order)
        rest = (estimate.committed_option_id.printing_job_ids
                - job - backorder)
        line = rest.outsource_po_line_ids
        self.assertEqual(line.product_qty, 3000)
        self.assertAlmostEqual(line.price_unit, request.price_unit, places=2)
        self.assertIn('3,000', line.name)
        self.assertNotIn('5,000', line.name)

    def test_job_closed_short_is_not_topped_up(self):
        """Production ended it at that quantity; nothing was cancelled."""
        _spec, estimate, order, job = self._confirmed_job()
        self._close_short(job, 4900)
        self._reconfirm(order)
        self.assertEqual(estimate.committed_option_id.printing_job_ids, job)

    def test_replaced_job_closed_short_is_not_topped_up(self):
        """The first job was cancelled, but the second one replaced it."""
        _spec, estimate, order, job = self._confirmed_job()
        self._reconfirm(order)
        fresh = self._live_job(estimate)
        self._close_short(fresh, 4900)
        self._reconfirm(order)
        self.assertEqual(
            estimate.committed_option_id.printing_job_ids, job + fresh)
        self.assertEqual(fresh.job_short_quantity, 100)

    def test_cancelled_rest_of_a_replacement_is_produced(self):
        _spec, estimate, order, job = self._confirmed_job()
        self._reconfirm(order)
        fresh = self._live_job(estimate)
        backorder = self._split_job(fresh, 2000)
        self._reconfirm(order)
        rest = (estimate.committed_option_id.printing_job_ids
                - job - fresh - backorder)
        self.assertEqual(rest.mapped('product_qty'), [3000.0])

    def test_reduced_vendor_order_is_completed(self):
        """Purchasing cut the order down to the finished part."""
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        line = job.outsource_po_line_ids
        line.order_id.button_confirm()
        backorder = self._split_job(job, 2000)
        line.product_qty = 2000
        self._reconfirm(order)
        rest = (estimate.committed_option_id.printing_job_ids
                - job - backorder)
        request = rest.outsource_po_line_ids
        self.assertEqual(request.mapped('product_qty'), [3000.0])
        self.assertEqual(request.order_id.state, 'draft')
        self.assertNotEqual(request.order_id, line.order_id)
        self.assertAlmostEqual(request.price_unit, line.price_unit, places=2)
        self.assertEqual((line.printing_job_id, line.product_qty),
                         (job, 2000.0))
        self.assertIn(f'{line.order_id.name} does not cover',
                      ' '.join(rest.message_ids.mapped('body')))

    def test_partly_received_vendor_work_is_topped_up(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        line = job.outsource_po_line_ids
        line.order_id.button_confirm()
        line.qty_received = 100
        self._reconfirm(order)
        fresh = self._live_job(estimate)
        self.assertEqual(line.printing_job_id, fresh, "4,900 still to come")
        request = fresh.outsource_po_line_ids - line
        self.assertEqual(request.mapped('product_qty'), [100.0])
        self.assertEqual(request.order_id.state, 'draft')
        self.assertIn('is requested again',
                      ' '.join(fresh.message_ids.mapped('body')))

    def test_draft_vendor_bill_does_not_use_up_the_order(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        line = job.outsource_po_line_ids
        line.order_id.button_confirm()
        line.order_id.action_create_invoice()
        self.assertEqual(line.order_id.invoice_ids.state, 'draft')
        self.assertGreater(line.qty_invoiced, 0)
        self._reconfirm(order)
        self.assertEqual(self._live_job(estimate).outsource_po_line_ids, line)

    def test_reconfirmed_order_replaces_cancelled_vendor_order(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        purchase = job.outsource_po_line_ids.order_id
        purchase.button_confirm()
        order.action_cancel()
        purchase.button_cancel()
        order.action_draft()
        order.action_confirm()
        fresh_purchase = (
            self._live_job(estimate).outsource_po_line_ids.order_id)
        self.assertEqual(fresh_purchase.state, 'draft')
        self.assertNotEqual(fresh_purchase, purchase)
