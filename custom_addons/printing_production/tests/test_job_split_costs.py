# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobSplitCosts(PrintingProductionCommon):
    """A job split into backorders was sold and estimated only once."""

    def test_shares_add_up_to_one_job(self):
        _spec, estimate, order, job = self._confirmed_job(with_foil=True)
        option = estimate.committed_option_id
        purchase = job.outsource_po_line_ids.order_id
        purchase.button_confirm()
        outsourced = job.actual_outsource_cost
        self.assertGreater(outsourced, 0)
        self.assertAlmostEqual(job.planned_total_cost, option.planned_cost)
        backorder = self._split_job(job, 2000)
        parts = job + backorder
        self.assertEqual(parts.mapped('product_qty'), [2000.0, 3000.0])
        self.assertAlmostEqual(
            job.planned_total_cost, option.planned_cost * 0.4, delta=1)
        self.assertAlmostEqual(
            backorder.planned_total_cost, option.planned_cost * 0.6, delta=1)
        self.assertAlmostEqual(
            sum(parts.mapped('planned_revenue')), option.price_total, delta=2)
        self.assertAlmostEqual(
            sum(parts.mapped('planned_material_cost')),
            sum(option.line_ids.filtered(
                lambda l: l.section == 'material').mapped('amount')),
            delta=2)
        self.assertAlmostEqual(
            sum(parts.mapped('actual_outsource_cost')), outsourced, delta=2)
        order._create_invoices().action_post()
        self.assertAlmostEqual(
            sum(parts.mapped('actual_revenue')),
            order.order_line.price_subtotal, delta=2)

    def test_partial_invoice_belongs_to_the_finished_part(self):
        _spec, _estimate, order, job = self._confirmed_job()
        price = order.order_line.price_subtotal
        backorder = self._split_job(job, 2000)
        invoice = order._create_invoices()
        invoice.invoice_line_ids.quantity = 2000
        invoice.action_post()
        self.assertAlmostEqual(job.actual_revenue, price * 0.4, delta=1)
        self.assertTrue(job.job_is_invoiced)
        self.assertEqual(backorder.actual_revenue, 0.0)
        self.assertFalse(backorder.job_is_invoiced)
        order._create_invoices().action_post()
        self.assertAlmostEqual(job.actual_revenue, price * 0.4, delta=1)
        self.assertAlmostEqual(backorder.actual_revenue, price * 0.6, delta=1)
        self.assertTrue(backorder.job_is_invoiced)

    def test_corrected_partial_invoice(self):
        """An invoice credited by hand and issued again is not counted twice."""
        _spec, _estimate, order, job = self._confirmed_job()
        price = order.order_line.price_subtotal
        backorder = self._split_job(job, 2000)
        invoice = order._create_invoices()
        invoice.invoice_line_ids.quantity = 2000
        invoice.action_post()
        refund = invoice._reverse_moves(
            [{'invoice_date': fields.Date.today()}])
        refund.reversed_entry_id = False
        refund.action_post()
        self.assertFalse(job.job_is_invoiced)
        corrected = order._create_invoices()
        corrected.invoice_line_ids.quantity = 2000
        corrected.action_post()
        self.assertAlmostEqual(job.actual_revenue, price * 0.4, delta=1)
        self.assertTrue(job.job_is_invoiced)
        self.assertEqual(backorder.actual_revenue, 0.0)
        self.assertFalse(backorder.job_is_invoiced)

    def test_cancelled_backorder_carries_nothing(self):
        _spec, estimate, _order, job = self._confirmed_job(with_foil=True)
        option = estimate.committed_option_id
        purchase = job.outsource_po_line_ids.order_id
        backorder = self._split_job(job, 2000)
        self.assertTrue(job.bom_id.active)
        backorder.action_cancel()
        self.assertEqual(backorder.state, 'cancel')
        self.assertEqual(backorder.planned_total_cost, 0.0)
        self.assertAlmostEqual(
            job.planned_total_cost, option.planned_cost, delta=1)
        self.assertNotEqual(
            purchase.state, 'cancel', "the finished part used the foil")
        self.assertFalse(job.bom_id.active, "the job chain is finished")

    def test_short_job_is_not_called_favorable(self):
        _spec, estimate, _order, job = self._confirmed_job()
        ordered = estimate.committed_option_id.quantity
        self.assertEqual(ordered, 5000)
        self.assertFalse(job.job_short_quantity)
        backorder = self._split_job(job, 2000)
        self.assertFalse(job.job_short_quantity, "the rest is still planned")
        backorder.action_cancel()
        self.assertEqual(job.job_short_quantity, 3000)
        self.assertIn('3,000 of 5,000', job.job_short_note)
        self.assertLess(job.cost_variance, 0)
        self.assertNotIn('Favorable', job.cost_variance_label)
        self.assertIn('3,000 of 5,000', job.cost_variance_label)
        self.assertNotIn('text-success', job.job_cost_table_html)
        self.assertFalse(backorder.cost_variance_label)
        self.assertFalse(backorder.job_short_quantity)

    def test_job_closed_without_backorder_is_short(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        self._close_short(job, 4000)
        self.assertEqual(job.state, 'done')
        self.assertEqual(job.job_short_quantity, 1000)

    def test_complete_job_is_not_short(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        backorder = self._split_job(job, 2000)
        backorder.action_assign()
        backorder.qty_producing = 3000
        backorder.move_raw_ids.picked = True
        backorder.button_mark_done()
        self.assertEqual(backorder.state, 'done')
        self.assertFalse((job + backorder).filtered('job_short_quantity'))
        self.assertFalse(job.job_short_note)

    def test_running_job_has_saved_nothing_yet(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        self.assertLess(job.cost_variance, 0)
        self.assertNotIn('Favorable', job.cost_variance_label)
        self.assertIn('Not completed', job.cost_variance_label)
        self.assertFalse(job.variance_driver)
        self.assertNotIn('text-success', job.job_cost_table_html)

    def test_unlogged_machine_time_is_not_booked_twice(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        planned = sum(job.workorder_ids.mapped('duration_expected'))
        self.assertGreater(planned, 0)
        backorder = self._split_job(job, 2000)
        self.assertAlmostEqual(
            sum(job.workorder_ids.mapped('duration_expected')),
            planned * 0.4, delta=0.1)
        # Nobody logged time, so Odoo books the expected minutes.
        self.assertAlmostEqual(
            sum(job.workorder_ids.mapped('duration')),
            planned * 0.4, delta=0.5)
        self.assertAlmostEqual(
            sum(backorder.workorder_ids.mapped('duration_expected')),
            planned * 0.6, delta=0.1)

    def test_print_jobs_are_not_merged(self):
        _spec, _estimate, _order, first = self._confirmed_job()
        _spec, _estimate, _order, second = self._confirmed_job()
        with self.assertRaisesRegex(UserError, 'Print jobs'):
            (first + second).action_merge()
