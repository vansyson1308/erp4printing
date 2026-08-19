# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Production materialization — the Candidate-B generator.

Committed estimate option -> job BoM snapshot -> standard Manufacturing
Order. Validated by the CP1 architecture spike (§J matrix, 24/24 green;
custom_addons/docs/CP1_MRP_SPIKE_DECISION.md).
"""
from collections import defaultdict

from odoo import Command, models
from odoo.exceptions import UserError

# Estimate line sections that become BoM operations when they carry an
# internal work center.
OPERATION_SECTIONS = ('prepress', 'printing', 'finishing', 'packing')


class PrintingEstimateOption(models.Model):
    _inherit = 'printing.estimate.option'

    def _generate_production_job(self, sale_line):
        """Create the job BoM snapshot and its Manufacturing Order."""
        self.ensure_one()
        if not self.is_committed:
            raise UserError(self.env._(
                "Only a committed option can generate a production job."))
        existing = self.env['mrp.production'].search(
            [('printing_estimate_option_id', '=', self.id),
             ('state', '!=', 'cancel')], limit=1)
        if existing:
            return existing
        bom = self._generate_bom_snapshot(sale_line.product_id)
        job = self._generate_manufacturing_order(sale_line, bom)
        job.message_post(body=self.env._(
            "Production job %(code)s created from confirmed quotation "
            "%(order)s.", code=job.job_code,
            order=sale_line.order_id.name))
        self._generate_outsource_purchase_orders(job)
        self.estimate_id._fire_printing_event(
            'printing.job.created', {'job': job.job_code})
        return job

    def _generate_bom_snapshot(self, product):
        self.ensure_one()
        material_lines = self.line_ids.filtered(
            lambda l: l.section == 'material' and l.product_id)
        operation_lines = self.line_ids.filtered(
            lambda l: l.section in OPERATION_SECTIONS
            and l.workcenter_id and l.duration_min > 0)
        bom_vals = {
            'product_tmpl_id': product.product_tmpl_id.id,
            'product_id': product.id,
            'product_qty': self.quantity,
            'type': 'normal',
            # Spike evidence: flexible consumption avoids warning-wizard
            # friction on partial production (§J row 6).
            'consumption': 'flexible',
            'allow_operation_dependencies': True,
            'is_printing_snapshot': True,
            'printing_estimate_option_id': self.id,
            'code': self.display_name,
            'bom_line_ids': [
                Command.create({
                    'product_id': line.product_id.id,
                    'product_qty': line.quantity,
                }) for line in material_lines
            ],
            'operation_ids': [
                Command.create({
                    'name': line.process_id.name or line.name,
                    'workcenter_id': line.workcenter_id.id,
                    'time_mode': 'manual',
                    'time_cycle_manual': line.duration_min,
                    'sequence': line.sequence,
                    'printing_process_id': line.process_id.id,
                }) for line in operation_lines
            ],
        }
        # System-generated production document: rights are elevated (sudo
        # keeps the acting user for chatter/audit) so a salesperson's order
        # confirmation can materialize production without MRP create ACLs.
        bom = self.env['mrp.bom'].sudo().with_context(
            printing_generator=True).create(bom_vals)
        # Linear dependency chain in estimate line order — each operation
        # is blocked by the previous one (spike §J row 3).
        operations = bom.operation_ids.sorted(
            key=lambda op: (op.sequence, op.id))
        for previous, operation in zip(operations, operations[1:]):
            operation.with_context(printing_generator=True).write({
                'blocked_by_operation_ids': [Command.link(previous.id)]})
        return bom

    def _generate_manufacturing_order(self, sale_line, bom):
        self.ensure_one()
        spec = self.estimate_id.spec_id
        job = self.env['mrp.production'].sudo().create({
            'product_id': sale_line.product_id.id,
            'product_qty': self.quantity,
            'bom_id': bom.id,
            'origin': sale_line.order_id.name,
            'is_printing_job': True,
            'job_code': self.env['ir.sequence'].next_by_code('printing.job'),
            'printing_spec_id': spec.id,
            'printing_estimate_option_id': self.id,
            'artwork_required': spec.family_id.require_artwork_gate,
            'sale_line_id': sale_line.id,
            'date_deadline': sale_line.order_id.commitment_date,
        })
        job.action_confirm()
        return job

    def _generate_outsource_purchase_orders(self, job):
        """One draft PO per vendor for outsourced estimate lines."""
        self.ensure_one()
        outsource_lines = self.line_ids.filtered(
            lambda l: l.section == 'outsource' and l.resource_id.vendor_id)
        by_vendor = defaultdict(lambda: self.env['printing.estimate.line'])
        for line in outsource_lines:
            by_vendor[line.resource_id.vendor_id] |= line
        orders = self.env['purchase.order']
        for vendor, lines in by_vendor.items():
            order_lines = []
            for line in lines:
                product = line.resource_id.service_product_id
                if not product:
                    raise UserError(self.env._(
                        "Outsourced capability %(resource)s needs a service "
                        "product to generate purchase orders.",
                        resource=line.resource_id.display_name))
                quantity = line.quantity or 1.0
                order_lines.append(Command.create({
                    'product_id': product.id,
                    'name': f"[{job.job_code}] {line.name}",
                    'product_qty': quantity,
                    'price_unit': line.amount / quantity,
                    'printing_job_id': job.id,
                }))
            orders |= self.env['purchase.order'].sudo().create({
                'partner_id': vendor.id,
                'origin': job.job_code,
                'order_line': order_lines,
            })
        return orders
