# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    printing_job_id = fields.Many2one(
        'mrp.production', string='Print Job', copy=False,
        index='btree_not_null',
        domain=[('is_printing_job', '=', True)],
        help="Job this external cost belongs to — the relational link used "
             "by the Job Cost Summary.")

    def _get_billed_quantity(self, move_type='in_invoice'):
        """Quantity on posted vendor bills, in the unit of this line."""
        self.ensure_one()
        return sum(
            line.product_uom_id._compute_quantity(
                line.quantity, self.product_uom_id)
            for line in self.invoice_lines
            if line.parent_state == 'posted'
            and line.display_type == 'product'
            and line.move_id.move_type == move_type)

    def _get_open_quantity(self):
        """Work the vendor still has to deliver, in the unit of the product.

        A posted bill counts as delivered unless it was credited; a draft
        one proves nothing.
        """
        self.ensure_one()
        used = max(self.qty_received, self._get_billed_quantity()
                   - self._get_billed_quantity('in_refund'))
        return self.product_uom_id._compute_quantity(
            max(self.product_qty - used, 0.0), self.product_id.uom_id)

    def _get_printing_job_cost(self):
        """Cost of this outsourced line in company currency.

        Posted vendor bills count at their accounting balance, so a credit
        note lowers the cost and foreign bills are already converted. The
        quantity of a confirmed order that no bill covers yet is added at
        order value. Credit notes do not re-open that commitment: a price
        credit on a fully billed line must not bring the order value back.
        """
        self.ensure_one()
        bill_lines = self.invoice_lines.filtered(
            lambda line: line.parent_state == 'posted'
            and line.display_type == 'product')
        cost = sum(bill_lines.mapped('balance'))
        order = self.order_id
        if order.state == 'purchase' and self.product_qty:
            open_share = max(
                1.0 - self._get_billed_quantity() / self.product_qty, 0.0)
            cost += (self.price_subtotal * open_share
                     / (order.currency_rate or 1.0))
        return cost


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    printing_job_ids = fields.Many2many(
        'mrp.production', compute='_compute_printing_job_ids')

    @api.depends('order_line.printing_job_id')
    def _compute_printing_job_ids(self):
        for order in self:
            order.printing_job_ids = order.order_line.printing_job_id

    def _get_printing_purchaser(self):
        """User to ask about this order: somebody who can work on it."""
        self.ensure_one()
        users = self.env['res.users'].sudo()
        candidates = (
            users | self.user_id | self.partner_id.buyer_id | self.env.user)
        return candidates.filtered(
            lambda user: user.active and self.company_id in user.company_ids
            and user.has_group('purchase.group_purchase_user')
        )[:1] or users.search([
            ('all_group_ids', 'in',
             self.env.ref('purchase.group_purchase_user').ids),
            ('company_ids', 'in', self.company_id.ids),
            ('share', '=', False)], order='id', limit=1)
