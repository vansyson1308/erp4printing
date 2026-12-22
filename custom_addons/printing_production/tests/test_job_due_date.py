# Part of the Printing ERP Reference Product. License: LGPL-3.
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobDueDate(PrintingProductionCommon):

    def test_no_promise_no_due_date(self):
        """Zero lead time: a job must not be born late."""
        _spec, _estimate, _order, job = self._confirmed_job()
        self.assertFalse(job.date_deadline)

    def test_delivery_date_wins(self):
        _spec, estimate, order = self._quotation()
        promised = fields.Datetime.now() + timedelta(days=4)
        order.commitment_date = promised
        order.order_line.customer_lead = 9
        order.action_confirm()
        self.assertEqual(self._live_job(estimate).date_deadline, promised)

    def test_lead_time_is_the_fallback(self):
        _spec, estimate, order = self._quotation()
        order.order_line.customer_lead = 7
        order.action_confirm()
        self.assertEqual(
            self._live_job(estimate).date_deadline,
            order.date_order + timedelta(days=7))

    def test_new_delivery_date_reaches_the_job(self):
        _spec, _estimate, order, job = self._confirmed_job()
        promised = fields.Datetime.now() + timedelta(days=5)
        order.commitment_date = promised
        self.assertEqual(job.date_deadline, promised)
        order.commitment_date = promised + timedelta(days=2)
        self.assertEqual(job.date_deadline, promised + timedelta(days=2))
        # A backorder inherits the date the customer was last given.
        backorder = self._split_job(job, 2000)
        self.assertEqual(
            backorder.date_deadline, promised + timedelta(days=2))
        # The finished part keeps its history.
        order.commitment_date = promised + timedelta(days=9)
        self.assertEqual(job.date_deadline, promised + timedelta(days=2))
        self.assertEqual(
            backorder.date_deadline, promised + timedelta(days=9))
        order.commitment_date = False
        self.assertFalse(backorder.date_deadline)
