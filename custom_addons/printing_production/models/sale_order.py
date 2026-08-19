# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    printing_job_ids = fields.One2many(
        'mrp.production', compute='_compute_printing_job_ids')
    printing_job_count = fields.Integer(
        compute='_compute_printing_job_ids')

    @api.depends('order_line.printing_estimate_option_id')
    def _compute_printing_job_ids(self):
        for order in self:
            jobs = self.env['mrp.production'].search([
                ('sale_line_id', 'in', order.order_line.ids),
                ('is_printing_job', '=', True)])
            order.printing_job_ids = jobs
            order.printing_job_count = len(jobs)

    def action_confirm(self):
        # super() runs the estimation commitment (option committed, spec
        # locked) before the generator materializes production.
        result = super().action_confirm()
        for line in self.order_line.filtered('printing_estimate_option_id'):
            line.printing_estimate_option_id._generate_production_job(line)
        return result

    def action_view_printing_jobs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Print Jobs'),
            'res_model': 'mrp.production',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.printing_job_ids.ids)],
        }
