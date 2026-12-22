# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare
from odoo.tools.misc import formatLang


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    printing_estimate_id = fields.Many2one(
        'printing.estimate', copy=False, index='btree_not_null')
    printing_estimate_option_id = fields.Many2one(
        'printing.estimate.option', copy=False,
        help="Committed commercial option — the authoritative planned cost "
             "snapshot for this line.")
    printing_spec_id = fields.Many2one(
        related='printing_estimate_id.spec_id', store=True)

    # Commercial truth guard: once an option is committed, the ordered
    # quantity/price/product must keep matching the committed snapshot.
    # Changes go through a new estimate version (amendment flow).
    COMMITTED_LINE_PROTECTED = {'product_uom_qty', 'product_uom_id',
                                'price_unit', 'product_id',
                                'printing_estimate_option_id'}

    def write(self, vals):
        if set(vals) & self.COMMITTED_LINE_PROTECTED:
            # sudo: whoever may edit the order must get this message, also
            # without the right to read estimates.
            for line in self.sudo():
                option = line.printing_estimate_option_id
                if option.is_committed:
                    raise UserError(self.env._(
                        "Order line %(line)s is bound to committed option "
                        "%(option)s; quantity, price and product cannot "
                        "change. Create a new estimate version for a "
                        "commercial amendment.",
                        line=line.display_name,
                        option=option.display_name))
        return super().write(vals)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    # Estimates carry costs. Without the groups every sales order would end
    # in an access error for users who may not read them.
    printing_estimate_ids = fields.One2many(
        'printing.estimate', 'sale_order_id',
        groups='printing_core.group_printing_estimator')
    printing_estimate_count = fields.Integer(
        compute='_compute_printing_estimate_count',
        groups='printing_core.group_printing_estimator')

    @api.depends('printing_estimate_ids')
    def _compute_printing_estimate_count(self):
        for order in self:
            order.printing_estimate_count = len(order.printing_estimate_ids)

    def action_view_printing_estimates(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Estimates'),
            'res_model': 'printing.estimate',
            'view_mode': 'list,form',
            'domain': [('sale_order_id', '=', self.id)],
        }

    def _confirmation_error_message(self):
        """Checked before anything is confirmed, also for the customer's own
        acceptance on the portal."""
        return (super()._confirmation_error_message()
                or self._printing_blocked_message())

    def _has_to_be_signed(self):
        return super()._has_to_be_signed() and not self._printing_blocked()

    def _has_to_be_paid(self):
        # Nobody may pay for an offer that cannot be confirmed afterwards.
        return super()._has_to_be_paid() and not self._printing_blocked()

    def _printing_blocked(self):
        return bool(self._printing_confirmation_error())

    def _printing_revision_notice(self):
        """What the customer reads on the portal in place of the buttons that
        sign, pay or reject a blocked quotation; False when it is open."""
        self.ensure_one()
        if (self.state not in ('draft', 'sent') or self.is_expired
                or not self._printing_blocked()):
            return False
        return self._printing_revision_text()

    def _printing_revision_text(self):
        # No internal references: a customer reads this.
        return self.env._(
            "This quotation is being revised. Please contact us for the "
            "updated offer.")

    def _printing_blocked_message(self):
        """Why the quotation cannot be accepted, worded for the reader."""
        error = self._printing_confirmation_error()
        if error and not self.env.user._is_internal():
            return self._printing_revision_text()  # accepting online
        return error

    def _check_printing_payable(self):
        """Refuse a payment started from a payment link or from a page that
        was opened before the quotation was blocked."""
        for order in self.filtered(lambda o: o.state in ('draft', 'sent')):
            error = order._printing_blocked_message()
            if error:
                raise UserError(error)

    def _printing_hold_payment(self):
        """Whether money that arrived must not confirm this quotation.

        The payment stays booked on the order; confirming would fail and
        take the booking of the payment down with it.
        """
        self.ensure_one()
        error = (self.state in ('draft', 'sent')
                 and self._printing_confirmation_error())
        if error:
            self.message_post(
                body=self.env._(
                    "A payment was received, but the quotation stays open. "
                    "%(reason)s", reason=error),
                author_id=self.env.ref('base.partner_root').id,
                partner_ids=self.user_id.partner_id.ids)
        return bool(error)

    def _printing_confirmation_error(self):
        self.ensure_one()
        # sudo: estimates carry costs, so not everybody who may confirm the
        # order may read them. Only this verdict leaves the method.
        for line in self.sudo().order_line.filtered(
                'printing_estimate_option_id'):
            option = line.printing_estimate_option_id
            estimate = option.estimate_id
            other = line.search([
                ('printing_estimate_id', '=', estimate.id),
                ('order_id.state', '=', 'sale'),
                ('id', '!=', line.id),
            ], limit=1).order_id
            if other:
                return self.env._(
                    "%(order)s cannot be confirmed: estimate %(name)s is "
                    "already sold on %(other)s. Create a new estimate "
                    "version to sell the job again.",
                    order=self.name, name=estimate.name, other=other.name)
            if option.is_committed:
                continue
            if estimate.committed_option_id:
                return self.env._(
                    "%(order)s cannot be confirmed: another option of "
                    "%(name)s is already committed. Create a new estimate "
                    "version.", order=self.name, name=estimate.name)
            # A superseded version is still an offer the customer holds; it
            # is replaced when the new version generates its quotation.
            if estimate.state not in ('approved', 'superseded'):
                return self.env._(
                    "%(order)s cannot be confirmed: estimate %(name)s is not "
                    "approved.", order=self.name, name=estimate.name)
            if estimate._inputs_changed():
                return self.env._(
                    "%(order)s cannot be confirmed. %(reason)s",
                    order=self.name, reason=estimate._outdated_message())
            # Committing locks the specification. Estimates from before the
            # fingerprint do not notice that something was removed from it.
            spec = estimate.spec_id
            missing = spec.state == 'draft' and spec._missing_values()
            if missing:
                return self.env._(
                    "%(order)s cannot be confirmed: specification %(name)s "
                    "is not complete: %(problems)s.",
                    order=self.name, name=spec.name,
                    problems="; ".join(missing))
            # The option is priced in the unit of the product; the line may
            # be sold in another one.
            ordered = line.product_uom_id._compute_quantity(
                line.product_uom_qty, line.product_id.uom_id, round=False)
            if float_compare(ordered, option.quantity, precision_digits=2):
                return self.env._(
                    "%(order)s cannot be confirmed: it sells %(ordered)s "
                    "units but the selected option of %(name)s was priced "
                    "for %(priced)s. Select the option with the ordered "
                    "quantity, or add that quantity to the specification.",
                    order=self.name, name=estimate.name,
                    ordered=formatLang(
                        self.env, ordered, digits=0),
                    priced=formatLang(self.env, option.quantity, digits=0))
        return False

    def action_confirm(self):
        # The check above only sees orders that are confirmed already, not
        # the ones selected together in the list.
        lines = self.sudo().order_line.filtered('printing_estimate_option_id')
        if len(lines) > len(lines.printing_estimate_option_id.estimate_id):
            raise UserError(self.env._(
                "The same printing estimate is sold on more than one of "
                "these order lines. Confirm only one of them."))
        result = super().action_confirm()
        self._commit_printing_options()
        return result

    def _commit_printing_options(self):
        """Commit the sold options and lock their specifications."""
        # sudo: a consequence of the order, not an edit of the estimate; the
        # acting user stays the author in the chatter.
        for line in self.sudo().order_line.filtered(
                'printing_estimate_option_id'):
            option = line.printing_estimate_option_id
            estimate = option.estimate_id
            option._mark_committed()
            if option.sale_line_id != line:
                option.sale_line_id = line
            if estimate.sale_order_id != line.order_id:
                # An earlier quotation was reopened: this is the order now.
                estimate.sale_order_id = line.order_id
            spec = estimate.spec_id
            if spec.state != 'locked':
                spec.action_lock()
            estimate._fire_printing_event('printing.quote.committed')
