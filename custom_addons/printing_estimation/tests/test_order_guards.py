# Part of the Printing ERP Reference Product. License: LGPL-3.
"""What may be confirmed, paid and committed, by whom and how often."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import EstimateCase


@tagged('post_install', '-at_install', 'printing_flow')
class TestOrderGuards(EstimateCase):

    def _quotation(self, estimate=None):
        estimate = estimate or self._computed_estimate()
        if estimate.state == 'computed':
            estimate.action_approve()
        estimate.action_generate_quotation()
        return estimate, estimate.sale_order_id

    # ------------------------------------------------------------------
    # One estimate, one order
    # ------------------------------------------------------------------

    def _reopened_twice(self):
        """Two open quotations of one estimate."""
        estimate, first = self._quotation()
        first.action_cancel()
        _estimate, second = self._quotation(estimate)
        self.assertNotEqual(first, second)
        first.action_draft()
        return estimate, first, second

    def test_option_is_not_sold_on_two_orders(self):
        estimate, first, second = self._reopened_twice()
        second.action_confirm()
        with self.assertRaises(UserError) as error:
            first.action_confirm()
        self.assertIn(second.name, str(error.exception))
        self.assertEqual(first.state, 'draft')
        self.assertEqual(
            estimate.committed_option_id.sale_line_id, second.order_line)

    def test_reopened_order_becomes_the_order_of_the_estimate(self):
        estimate, first, second = self._reopened_twice()
        first.action_confirm()
        self.assertEqual(estimate.sale_order_id, first)
        self.assertEqual(
            estimate.committed_option_id.sale_line_id, first.order_line)
        with self.assertRaises(UserError):
            second.action_confirm()
        # Nor can a third quotation be generated for the sold estimate.
        second.action_cancel()
        with self.assertRaises(UserError):
            estimate.action_generate_quotation()

    def test_two_orders_of_one_estimate_confirmed_together(self):
        _estimate, first, second = self._reopened_twice()
        with self.assertRaises(UserError):
            (first + second).action_confirm()

    def test_other_option_of_a_committed_estimate(self):
        estimate, first = self._quotation()
        first.action_cancel()
        estimate.option_ids.filtered(
            lambda o: o.quantity == 5000).action_select()
        _estimate, second = self._quotation(estimate)
        second.action_confirm()
        second.action_cancel()
        first.action_draft()
        with self.assertRaises(UserError) as error:
            first.action_confirm()
        self.assertIn('already committed', str(error.exception))

    def test_cancelled_order_can_be_confirmed_again(self):
        estimate, order = self._quotation()
        order.action_confirm()
        order.action_cancel()
        order.action_draft()
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertEqual(
            estimate.committed_option_id.sale_line_id, order.order_line)

    # ------------------------------------------------------------------
    # Units
    # ------------------------------------------------------------------

    def test_quantity_is_compared_in_the_unit_of_the_product(self):
        dozen = self.env.ref('uom.product_uom_dozen')
        estimate, order = self._quotation()
        line = order.order_line
        unit = line.product_uom_id
        line.product_uom_id = dozen
        self.assertEqual(line.product_uom_qty, 1000)
        with self.assertRaises(UserError) as error:
            order.action_confirm()
        self.assertIn('12,000', str(error.exception).replace('.', ','))
        # Selecting the option restores its quantity and its unit.
        estimate.selected_option_id.action_select()
        self.assertEqual(line.product_uom_id, unit)
        order.action_confirm()
        with self.assertRaises(UserError):
            line.product_uom_id = dozen

    # ------------------------------------------------------------------
    # Signature and payment
    # ------------------------------------------------------------------

    def test_blocked_quotation_is_neither_signed_nor_paid(self):
        _estimate, order = self._quotation()
        order.write({'require_signature': True, 'require_payment': True,
                     'prepayment_percent': 1.0})
        self.assertTrue(order._has_to_be_signed())
        self.assertTrue(order._has_to_be_paid())
        order._check_printing_payable()
        self.assertFalse(order._printing_hold_payment())
        self.spec.component_ids.colours_back = 0
        self.assertFalse(order._has_to_be_signed())
        self.assertFalse(order._has_to_be_paid())
        # A payment link or an old page is refused, without internal names.
        public = self.env.ref('base.public_user')
        with self.assertRaises(UserError) as error:
            order.with_user(public).sudo()._check_printing_payable()
        self.assertNotIn(_estimate.name, str(error.exception))
        # Money that is already on its way does not confirm the order.
        self.assertTrue(order._printing_hold_payment())
        self.assertIn('A payment was received', order.message_ids[0].body)
        self.assertEqual(order.state, 'draft')

    # ------------------------------------------------------------------
    # Specifications from before the checks
    # ------------------------------------------------------------------

    def test_accepted_order_ignores_later_plausibility_checks(self):
        """Approved in 0.1 on a draft specification that 0.2 would refuse."""
        estimate = self._computed_estimate()
        estimate.input_fingerprint = False
        self.spec.quantity_ids = [Command.create({'quantity': 1000})]
        with self.assertRaises(UserError):
            self.spec.action_mark_complete()
        self.assertEqual(self.spec.state, 'draft')
        _estimate, order = self._quotation(estimate)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')
        self.assertEqual(self.spec.state, 'locked')

    def test_incomplete_specification_blocks_before_the_customer_accepts(self):
        estimate = self._computed_estimate()
        estimate.input_fingerprint = False
        _estimate, order = self._quotation(estimate)
        self.spec.quantity_ids.unlink()
        public = self.env.ref('base.public_user')
        message = order.with_user(public).sudo()._confirmation_error_message()
        self.assertTrue(message)
        self.assertNotIn(self.spec.name, message)
        self.assertIn(self.spec.name, order._confirmation_error_message())

    # ------------------------------------------------------------------
    # Rights
    # ------------------------------------------------------------------

    def test_salesperson_without_printing_role_commits(self):
        """Covers the part of this addon; generating the job is tested with
        the production addon."""
        sales = new_test_user(
            self.env, 'flow_plain_sales',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads')
        estimate, order = self._quotation()
        with self.assertRaises(AccessError):
            estimate.with_user(sales).check_access('read')
        self.env.invalidate_all()
        sold = order.with_user(sales)
        self.assertFalse(sold._confirmation_error_message())
        sold._commit_printing_options()
        self.assertTrue(estimate.committed_option_id)
        self.assertEqual(self.spec.state, 'locked')
