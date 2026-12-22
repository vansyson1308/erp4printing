# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Production materialization — the Candidate-B generator.

Committed estimate option -> job BoM snapshot -> standard Manufacturing
Order. Validated by the CP1 architecture spike (§J matrix, 24/24 green;
custom_addons/docs/CP1_MRP_SPIKE_DECISION.md).
"""
from collections import defaultdict

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from odoo.addons.printing_estimation.models.engine_text import engine_text

from .mrp_bom import SNAPSHOT_GENERATOR

# Estimate line sections that become BoM operations when they carry an
# internal work center.
OPERATION_SECTIONS = ('prepress', 'printing', 'finishing', 'packing')

# Vendor orders keep two decimals: a smaller gap is rounding, not missing work.
QUANTITY_ROUNDING = 0.01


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

    def _get_uncovered_quantity(self):
        """Ordered copies that no job has produced or is going to."""
        self.ensure_one()
        return self.quantity - sum(
            part._get_job_quantity()
            for part in self.printing_job_ids if part.state != 'cancel')

    def _get_quantity_to_produce(self):
        """Copies a confirmation of the order has to put into production.

        Closing a job short is a decision of production. Next to completed
        parts only cancelled copies are made again, and only those of the
        latest job: it replaced all that was cancelled before it.
        """
        self.ensure_one()
        missing = self._get_uncovered_quantity()
        jobs = self.printing_job_ids
        cancelled = jobs.filtered(lambda j: j.state == 'cancel')
        if cancelled == jobs:
            return missing
        latest = jobs.sorted('id')[-1:].job_code
        return min(missing, sum(cancelled.filtered(
            lambda j: j.job_code == latest).mapped('product_uom_qty')))

    def _generate_production_job(self, sale_line):
        """Create the job BoM snapshot and its Manufacturing Order.

        When the order is confirmed again after a part of the job was
        completed, only the copies of its cancelled rest are produced.
        """
        self.ensure_one()
        # sudo: a consequence of the order, which may be confirmed by
        # salespeople who cannot read estimates. The acting user stays the
        # author in the chatter.
        # Everything below (BoM, MO, PO, sequence, warehouse, currency)
        # belongs to the company that sold the job, not to the active one.
        self = self.sudo().with_company(sale_line.company_id)
        if not self.is_committed:
            raise UserError(self.env._(
                "Only a committed option can generate a production job."))
        existing = self.printing_job_ids.filtered(
            lambda j: j.state != 'cancel')
        quantity = self._get_quantity_to_produce()
        if existing and sale_line.product_id.uom_id.compare(
                quantity, 0.0) <= 0:
            return existing[:1]
        bom = self._generate_bom_snapshot(sale_line.product_id)
        job = self._generate_manufacturing_order(sale_line, bom, quantity)
        job.message_post(body=self.env._(
            "Production job %(code)s created from confirmed quotation "
            "%(order)s.", code=job.job_code,
            order=sale_line.order_id.name))
        if existing:
            job.message_post(body=self.env._(
                "This job produces the missing %(missing)s of %(ordered)s "
                "copies; the others come from job %(jobs)s.",
                missing=formatLang(self.env, quantity, digits=0),
                ordered=formatLang(self.env, self.quantity, digits=0),
                jobs=", ".join(dict.fromkeys(existing.mapped('job_code')))))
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

    def _generate_manufacturing_order(self, sale_line, bom, quantity):
        self.ensure_one()
        spec = self.estimate_id.spec_id
        job = self.env['mrp.production'].sudo().create({
            'product_id': sale_line.product_id.id,
            # Less than the snapshot for the rest of a job: materials and
            # machine time follow, as for a backorder.
            'product_qty': quantity,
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
        work would be bought twice. What was already delivered or billed went
        into the cancelled job: that much has to be ordered again. The request
        of a completed part normally covers the whole order. It stays with
        that part, and what the part does not need serves the new job.

        :return: dict, the quantity still to be requested per estimate line
        """
        # sudo: see _generate_bom_snapshot.
        siblings = self.sudo().printing_job_ids - job
        live = siblings.filtered(lambda j: j.state != 'cancel')
        # Purchasing also cancels single lines by setting their quantity to 0.
        standing = siblings.outsource_po_line_ids.filtered(
            lambda l: l.order_id.state != 'cancel' and l.product_qty > 0)
        kept = standing.filtered(lambda l: l.printing_job_id in live)
        used = (standing - kept).filtered(
            lambda l: l._get_open_quantity() < l.product_uom_qty)
        by_work = standing.grouped(
            lambda l: (l.order_id.partner_id, l.product_id))
        spare = {work: sum((lines & kept).mapped('product_uom_qty'))
                 for work, lines in by_work.items()}
        share = job.product_qty / self.quantity
        live_share = (
            sum(part._get_job_quantity() for part in live) / self.quantity)
        reused = too_small = standing.browse()
        missing = {}
        for line in outsource_lines:
            resource = line.resource_id
            work = (resource.vendor_id, resource.service_product_id)
            same_work = by_work.get(work, standing.browse())
            ordered = line.quantity or 1.0
            # What the completed parts leave, then the cancelled jobs' orders.
            available = max(spare.get(work, 0.0) - ordered * live_share, 0.0)
            quantity = ordered * share - available
            spare[work] = max(-quantity, 0.0)
            for candidate in same_work - kept - reused:
                open_quantity = candidate._get_open_quantity()
                if quantity > QUANTITY_ROUNDING and open_quantity:
                    reused |= candidate
                    quantity -= open_quantity
            if quantity > QUANTITY_ROUNDING:
                missing[line] = quantity
                too_small |= same_work & (kept | reused)
        too_small -= used
        if too_small:
            job.message_post(body=self.env._(
                "Vendor order %(orders)s does not cover all outsourced work "
                "of this job. The missing quantity is requested on a new "
                "order.",
                orders=", ".join(too_small.order_id.mapped('name'))))
        if used and missing:
            job.message_post(body=self.env._(
                "Outsourced work of the cancelled job was already received "
                "or billed (%(orders)s) and is requested again. Check with "
                "the vendor what can still be used.",
                orders=", ".join(used.order_id.mapped('name'))))
        for order in reused.order_id:
            lines = order.order_line & reused
            old_codes = lines.printing_job_id.mapped('job_code')
            for line in lines:
                line.name = (line.name or '').replace(
                    f"[{line.printing_job_id.job_code}]", f"[{job.job_code}]")
            if order.origin in old_codes:
                order.origin = job.job_code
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
        return missing

    def _generate_outsource_purchase_orders(self, job):
        """One draft PO per vendor for outsourced estimate lines."""
        self.ensure_one()
        outsource_lines = self.line_ids.filtered(
            lambda l: l.section == 'outsource' and l.resource_id.vendor_id)
        missing = self._reuse_outsourced_work(job, outsource_lines)
        by_vendor = defaultdict(lambda: self.env['printing.estimate.line'])
        for line in missing:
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
                # Less than estimated for the rest of an order.
                quantity = missing[line]
                estimated = line.quantity or 1.0
                # The vendor reads this, and the ticket repeats it: say it in
                # the vendor's language, without our notes on the price.
                vendor_env = self.with_context(
                    lang=vendor.lang or self.env.lang).env
                message = (line.description_data or [None])[0]
                if message and quantity != estimated:
                    message = {**message, 'params': {
                        **message['params'], 'quantity': quantity}}
                work = engine_text(vendor_env, message, line.name)
                order_lines.append(Command.create({
                    'product_id': product.id,
                    'name': f"[{job.job_code}] {work}",
                    'product_qty': quantity,
                    'price_unit': line.amount / estimated,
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
