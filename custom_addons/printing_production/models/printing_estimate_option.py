# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Production materialization — the Candidate-B generator.

Committed estimate option -> job BoM snapshot -> standard Manufacturing
Order. Validated by the CP1 architecture spike (§J matrix, 24/24 green;
custom_addons/docs/CP1_MRP_SPIKE_DECISION.md).
"""
from collections import defaultdict

from odoo import Command, fields, models
from odoo.exceptions import UserError

from odoo.addons.printing_estimation.models.engine_text import engine_text

from .mrp_bom import SNAPSHOT_GENERATOR

# Estimate line sections that become BoM operations when they carry an
# internal work center.
OPERATION_SECTIONS = ('prepress', 'printing', 'finishing', 'packing')


class PrintingEstimate(models.Model):
    _inherit = 'printing.estimate'

    def _printing_event_text(self, event_name, payload):
        job = payload.get('job')
        if event_name == 'printing.job.created':
            return self.env._("Production job %(job)s created.", job=job)
        if event_name == 'printing.job.completed':
            return self.env._("Production job %(job)s completed.", job=job)
        return super()._printing_event_text(event_name, payload)


class PrintingEstimateOption(models.Model):
    _inherit = 'printing.estimate.option'

    printing_job_ids = fields.One2many(
        'mrp.production', 'printing_estimate_option_id',
        help="Every manufacturing order of this commitment: the original, "
             "its backorders, and jobs of earlier cancelled confirmations.")

    def _generate_production_job(self, sale_line):
        """Create the job BoM snapshot and its Manufacturing Order."""
        self.ensure_one()
        # Everything below (BoM, MO, PO, sequence, warehouse, currency)
        # belongs to the company that sold the job, not to the active one.
        self = self.with_company(sale_line.company_id)
        if not self.is_committed:
            raise UserError(self.env._(
                "Only a committed option can generate a production job."))
        existing = self.env['mrp.production'].sudo().search(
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
            printing_generator=SNAPSHOT_GENERATOR).create(bom_vals)
        # Linear dependency chain in estimate line order — each operation
        # is blocked by the previous one (spike §J row 3).
        operations = bom.operation_ids.sorted(
            key=lambda op: (op.sequence, op.id))
        for previous, operation in zip(operations, operations[1:]):
            operation.write({
                'blocked_by_operation_ids': [Command.link(previous.id)]})
        return bom

    def _next_job_code(self):
        # Databases installed before the sequence was shared have it bound
        # to one company; jobs of the others must not end up without a code.
        return (self.env['ir.sequence'].next_by_code('printing.job')
                or self.env.ref('printing_production.seq_printing_job')
                .sudo().next_by_id())

    def _generate_manufacturing_order(self, sale_line, bom):
        self.ensure_one()
        spec = self.estimate_id.spec_id
        job = self.env['mrp.production'].sudo().create({
            'product_id': sale_line.product_id.id,
            'product_qty': self.quantity,
            'bom_id': bom.id,
            'origin': sale_line.order_id.name,
            'is_printing_job': True,
            'job_code': self._next_job_code(),
            'printing_spec_id': spec.id,
            'printing_estimate_option_id': self.id,
            'artwork_required': spec.family_id.require_artwork_gate,
            'sale_line_id': sale_line.id,
            'date_deadline': sale_line._get_printing_due_date(),
        })
        job.action_confirm()
        return job

    def _reuse_outsourced_work(self, job, outsource_lines):
        """Take over what an earlier, cancelled job still has on order.

        Cancelling an order leaves confirmed vendor orders standing. When the
        order is confirmed again they serve the new job, otherwise the same
        work would be bought twice.

        :return: the estimate lines that need no new request
        """
        # sudo: see _generate_bom_snapshot.
        previous = (self.sudo().printing_job_ids - job).filtered(
            lambda j: j.state == 'cancel')
        # Purchasing also cancels single lines by setting their quantity to 0.
        available = previous.outsource_po_line_ids.filtered(
            lambda l: l.order_id.state != 'cancel' and l.product_qty > 0)
        reused = available.browse()
        covered = outsource_lines.browse()
        for line in outsource_lines:
            resource = line.resource_id
            match = (available - reused).filtered(
                lambda l: l.order_id.partner_id == resource.vendor_id
                and l.product_id == resource.service_product_id)[:1]
            if match:
                reused |= match
                covered |= line
        for order in reused.order_id:
            lines = order.order_line & reused
            old_codes = lines.printing_job_id.mapped('job_code')
            lines.printing_job_id = job
            # The request to cancel this order with the vendor is void.
            order.activity_ids.filtered(lambda a: any(
                code in (a.note or '') for code in old_codes
            )).action_feedback()
            order.message_post(body=self.env._(
                "The order was confirmed again: this outsourced work is now "
                "for print job %(job)s. Do not cancel it.",
                job=job.job_code))
        if reused:
            job.message_post(body=self.env._(
                "Outsourced work already on order is reused: %(orders)s.",
                orders=", ".join(reused.order_id.mapped('name'))))
        return covered

    def _generate_outsource_purchase_orders(self, job):
        """One draft PO per vendor for outsourced estimate lines."""
        self.ensure_one()
        outsource_lines = self.line_ids.filtered(
            lambda l: l.section == 'outsource' and l.resource_id.vendor_id)
        outsource_lines -= self._reuse_outsourced_work(job, outsource_lines)
        by_vendor = defaultdict(lambda: self.env['printing.estimate.line'])
        for line in outsource_lines:
            by_vendor[line.resource_id.vendor_id] |= line
        # sudo on the empty set too: a union keeps the environment of its left
        # side, and salespeople have no rights on purchase orders.
        orders = self.env['purchase.order'].sudo()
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
                # The vendor reads this, and the ticket repeats it: say it in
                # the vendor's language, without our notes on the price.
                vendor_env = self.with_context(
                    lang=vendor.lang or self.env.lang).env
                work = engine_text(
                    vendor_env, (line.description_data or [None])[0],
                    line.name)
                order_lines.append(Command.create({
                    'product_id': product.id,
                    'name': f"[{job.job_code}] {work}",
                    'product_qty': quantity,
                    'price_unit': line.amount / quantity,
                    'printing_job_id': job.id,
                }))
            orders |= orders.create({
                'partner_id': vendor.id,
                # Not the salesperson (or website visitor) who confirms.
                'user_id': vendor.sudo().buyer_id.filtered(
                    lambda user: job.company_id in user.company_ids).id,
                # Rate-card amounts: without this a vendor with a foreign
                # purchase currency would be ordered 5,000,000 USD.
                'currency_id': self.currency_id.id,
                'origin': job.job_code,
                'order_line': order_lines,
            })
        # Input VAT: only the purchase form's onchange sets it by itself.
        orders.order_line._compute_tax_id()
        return orders
