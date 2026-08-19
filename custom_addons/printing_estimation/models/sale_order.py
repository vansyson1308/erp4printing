# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError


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
    COMMITTED_LINE_PROTECTED = {'product_uom_qty', 'price_unit', 'product_id',
                                'printing_estimate_option_id'}

    def write(self, vals):
        if set(vals) & self.COMMITTED_LINE_PROTECTED:
            for line in self:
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

    printing_estimate_ids = fields.One2many(
        'printing.estimate', 'sale_order_id')
    printing_estimate_count = fields.Integer(
        compute='_compute_printing_estimate_count')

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

    def action_confirm(self):
        result = super().action_confirm()
        for line in self.order_line.filtered('printing_estimate_option_id'):
            option = line.printing_estimate_option_id
            option.mark_committed()
            if option.sale_line_id != line:
                option.sale_line_id = line
            spec = option.estimate_id.spec_id
            if spec.state != 'locked':
                spec.action_lock()
            option.estimate_id._fire_printing_event('printing.quote.committed')
        return result
