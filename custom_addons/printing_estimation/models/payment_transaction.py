# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, models


class PaymentTransaction(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        transactions = super().create(vals_list)
        # Refunds and captures of an earlier payment stay possible.
        transactions.filtered(
            lambda tx: not tx.source_transaction_id
        ).sale_order_ids._check_printing_payable()
        return transactions

    def _check_amount_and_confirm_order(self):
        held = self.filtered(
            lambda tx: len(tx.sale_order_ids) == 1
            and tx.sale_order_ids._printing_hold_payment())
        return super(
            PaymentTransaction, self - held)._check_amount_and_confirm_order()
