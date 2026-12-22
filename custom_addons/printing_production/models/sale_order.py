# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    printing_job_ids = fields.One2many(
        'mrp.production', 'sale_line_id',
        domain=[('is_printing_job', '=', True)])

    def _get_printing_due_date(self):
        """Date the customer was promised, or False when none was.

        Without a delivery date the order's lead time is used, but only when
        the product has one: with a zero lead time Odoo "expects" the order
        at the moment it is confirmed and every job would be born late.
        """
        self.ensure_one()
        if self.order_id.commitment_date:
            return self.order_id.commitment_date
        return self._expected_date() if self.customer_lead > 0 else False


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    printing_job_ids = fields.Many2many(
        'mrp.production', compute='_compute_printing_job_ids')
    printing_job_count = fields.Integer(
        compute='_compute_printing_job_ids')

    @api.depends('order_line.printing_job_ids.state')
    def _compute_printing_job_ids(self):
        for order in self:
            # sudo: order readers do not all hold manufacturing rights.
            jobs = order.sudo().order_line.printing_job_ids
            order.printing_job_ids = jobs
            # Like the manufacturing count next to it, without cancelled ones.
            order.printing_job_count = len(
                jobs.filtered(lambda j: j.state != 'cancel'))

    def write(self, vals):
        result = super().write(vals)
        if 'commitment_date' in vals:
            for line in self.order_line:
                line.sudo().printing_job_ids._update_job_due_date(
                    line._get_printing_due_date())
        return result

    def action_confirm(self):
        # super() runs the estimation commitment (option committed, spec
        # locked) before the generator materializes production.
        result = super().action_confirm()
        for line in self.order_line.filtered('printing_estimate_option_id'):
            line.printing_estimate_option_id._generate_production_job(line)
        return result

    def _action_cancel(self):
        """Stop the print jobs together with their order.

        A job on the press is refused rather than stopped from the office:
        paper and machine time are already spent, so production has to
        cancel or complete it first. Finished jobs have nothing to stop.
        """
        jobs = self.sudo().order_line.printing_job_ids
        for job in jobs.filtered(lambda j: j.state in ('progress', 'to_close')):
            raise UserError(self.env._(
                "Order %(order)s cannot be cancelled: job %(job)s is already "
                "in production. Ask production to cancel or complete the "
                "job first.",
                order=job.sale_line_id.order_id.name, job=job.job_code))
        waiting = jobs.filtered(lambda j: j.state in ('draft', 'confirmed'))
        # Before super(), which would otherwise schedule "quantity
        # decreased" activities on jobs that are being cancelled anyway.
        if waiting:
            waiting.action_cancel()
        for order in waiting.sale_line_id.order_id:
            order_jobs = waiting.filtered(
                lambda j: j.sale_line_id.order_id == order)
            for job in order_jobs:
                job.message_post(body=self.env._(
                    "Job cancelled together with order %(order)s.",
                    order=order.name))
            vendor_orders = order_jobs.outsource_po_line_ids.order_id.filtered(
                lambda po: po.state == 'purchase')
            if vendor_orders:
                order.message_post(body=self.env._(
                    "Outsourced work is still on order with the vendor: "
                    "%(orders)s. Purchasing has to cancel it separately.",
                    orders=", ".join(vendor_orders.mapped('name'))))
        return super()._action_cancel()

    def action_view_printing_jobs(self):
        self.ensure_one()
        # The jobs the button counts; cancelled ones only if nothing else is
        # left. sudo: only ids leave this method.
        jobs = self.sudo().printing_job_ids
        jobs = jobs.filtered(lambda j: j.state != 'cancel') or jobs
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Print Jobs'),
            'res_model': 'mrp.production',
            'context': {'create': False},
        }
        ref = self.env.ref
        form = (ref('printing_production.printing_job_form').id, 'form')
        if len(jobs) == 1:
            return {**action, 'view_mode': 'form', 'views': [form],
                    'res_id': jobs.id}
        # Named views: the default ones are the raw manufacturing screens.
        return {
            **action,
            'view_mode': 'list,kanban,form',
            'views': [
                (ref('printing_production.mrp_production_list_printing').id,
                 'list'),
                (ref('printing_production.printing_job_view_kanban').id,
                 'kanban'),
                form],
            'search_view_id': (
                ref('printing_production.printing_job_view_search').id,
                'search'),
            'domain': [('id', 'in', jobs.ids)],
        }
