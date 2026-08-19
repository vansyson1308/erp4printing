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


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    printing_job_ids = fields.Many2many(
        'mrp.production', compute='_compute_printing_job_ids')

    @api.depends('order_line.printing_job_id')
    def _compute_printing_job_ids(self):
        for order in self:
            order.printing_job_ids = order.order_line.printing_job_id
