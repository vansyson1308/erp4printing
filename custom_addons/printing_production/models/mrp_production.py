# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Print Job = extended mrp.production + relational-first job costing.

Cost layers (kept deliberately distinct — docs/JOB_COSTING.md):
* planned        = committed estimate option snapshot;
* actual         = documents relationally owned by this MO;
* managerial     = actual + configured overhead allocation (summary only);
* accounting     = native stock/MRP valuation (untouched here).
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

MACHINE_SECTIONS = ('prepress', 'printing')


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    is_printing_job = fields.Boolean(readonly=True, copy=False)
    job_code = fields.Char(readonly=True, copy=False, index='btree_not_null')
    printing_spec_id = fields.Many2one(
        'printing.spec', readonly=True, copy=False)
    printing_estimate_option_id = fields.Many2one(
        'printing.estimate.option', readonly=True, copy=False)
    printing_estimate_id = fields.Many2one(
        related='printing_estimate_option_id.estimate_id')
    job_partner_id = fields.Many2one(
        related='printing_spec_id.partner_id', string='Customer')

    # --- artwork reference gate (full artwork module is out of v0.1 scope) ---
    artwork_required = fields.Boolean(readonly=True, copy=False)
    artwork_approved = fields.Boolean(copy=False, tracking=True)
    artwork_approved_by = fields.Many2one('res.users', readonly=True, copy=False)
    artwork_approved_at = fields.Datetime(readonly=True, copy=False)

    job_title = fields.Char(
        related='printing_spec_id.title', string='Job Title')
    job_status_label = fields.Char(
        compute='_compute_job_status_label', string='Job Status')
    job_quantity_display = fields.Char(
        compute='_compute_job_quantity_display', string='Job Quantity')
    job_due_display = fields.Char(
        compute='_compute_job_due_display', string='Job Due Date')

    @api.depends('product_qty')
    def _compute_job_quantity_display(self):
        for production in self:
            production.job_quantity_display = (
                f"{production.product_qty:,.0f}")

    @api.depends('date_deadline')
    def _compute_job_due_display(self):
        # Header presentation: a due DATE, not the scheduling timestamp
        # (the native datetime stays editable in the Job group below).
        from odoo.tools.misc import format_date
        for production in self:
            production.job_due_display = format_date(
                self.env, production.date_deadline,
                date_format='d MMM y') if production.date_deadline else ''

    @api.depends('state')
    def _compute_job_status_label(self):
        labels = self._job_status_labels()
        for production in self:
            production.job_status_label = labels.get(
                production._job_status_key(), production.state)

    @api.depends('job_code', 'printing_spec_id.title', 'is_printing_job')
    def _compute_display_name(self):
        """Print jobs present business identity everywhere (breadcrumbs,
        browser title, relational fields); the technical MO reference in
        `name` (WH/MO/…) is untouched and stays available on the form's
        Technical tab. Standard manufacturing orders keep native naming."""
        printing = self.filtered(lambda p: p.is_printing_job and p.job_code)
        super(MrpProduction, self - printing)._compute_display_name()
        for production in printing:
            title = (production.printing_spec_id.title
                     or production.product_id.display_name or '')
            production.display_name = (
                f"{production.job_code} — {title}" if title
                else production.job_code)

    outsource_po_line_ids = fields.One2many(
        'purchase.order.line', 'printing_job_id')
    outsource_po_count = fields.Integer(
        compute='_compute_outsource_po_count')
    # compute_sudo: operators open jobs without rights on deliveries and
    # invoices; assigning those records as them refused the whole form.
    job_delivery_ids = fields.Many2many(
        'stock.picking', compute='_compute_job_document_counts',
        compute_sudo=True)
    job_delivery_count = fields.Integer(
        compute='_compute_job_document_counts',
        compute_sudo=True)
    job_invoice_ids = fields.Many2many(
        'account.move', compute='_compute_job_document_counts',
        compute_sudo=True)
    job_invoice_count = fields.Integer(
        compute='_compute_job_document_counts',
        compute_sudo=True)

    @api.depends('sale_line_id')
    def _compute_job_document_counts(self):
        for production in self:
            order = production.sudo().sale_line_id.order_id
            deliveries = order.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing')
            invoices = production.sudo().sale_line_id.invoice_lines.move_id
            production.job_delivery_ids = deliveries
            production.job_delivery_count = len(deliveries)
            production.job_invoice_ids = invoices
            production.job_invoice_count = len(invoices)

    def action_view_job_deliveries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Deliveries'),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.job_delivery_ids.ids)],
        }

    def action_view_job_invoices(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Invoices'),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.job_invoice_ids.ids)],
        }

    # --- job cost summary (computed, non-stored; relational-first) ---
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id)
    planned_material_cost = fields.Monetary(compute='_compute_job_costs')
    planned_machine_cost = fields.Monetary(compute='_compute_job_costs')
    planned_finishing_cost = fields.Monetary(compute='_compute_job_costs')
    planned_outsource_cost = fields.Monetary(compute='_compute_job_costs')
    planned_overhead_cost = fields.Monetary(compute='_compute_job_costs')
    planned_total_cost = fields.Monetary(compute='_compute_job_costs')
    planned_revenue = fields.Monetary(
        compute='_compute_job_costs', string='Planned Revenue (committed price)')
    actual_material_cost = fields.Monetary(compute='_compute_job_costs')
    actual_machine_cost = fields.Monetary(compute='_compute_job_costs')
    actual_finishing_cost = fields.Monetary(compute='_compute_job_costs')
    actual_outsource_cost = fields.Monetary(compute='_compute_job_costs')
    actual_waste_cost = fields.Monetary(compute='_compute_job_costs')
    actual_overhead_cost = fields.Monetary(compute='_compute_job_costs')
    actual_total_cost = fields.Monetary(compute='_compute_job_costs')
    actual_revenue = fields.Monetary(
        compute='_compute_job_costs', string='Revenue (posted invoices)')
    planned_margin = fields.Monetary(compute='_compute_job_costs')
    actual_margin = fields.Monetary(compute='_compute_job_costs')
    cost_variance = fields.Monetary(
        compute='_compute_job_costs',
        string='Cost Variance (Actual − Plan)',
        help="Actual total cost minus planned total cost. Negative means "
             "the job cost LESS than planned (favorable).")
    planned_margin_pct = fields.Float(
        compute='_compute_job_costs', string='Planned Margin %')
    actual_margin_pct = fields.Float(
        compute='_compute_job_costs', string='Actual Margin %')
    cost_variance_label = fields.Char(
        compute='_compute_job_costs', string='Variance Assessment')
    variance_driver = fields.Char(
        compute='_compute_job_costs', string='Largest Variance Driver')
    job_cost_table_html = fields.Html(
        compute='_compute_job_cost_table_html', sanitize=False,
        string='Cost Comparison')

    @api.depends('outsource_po_line_ids')
    def _compute_outsource_po_count(self):
        for production in self:
            production.outsource_po_count = len(
                production.outsource_po_line_ids.order_id)

    # ------------------------------------------------------------------
    # Gates
    # ------------------------------------------------------------------

    ARTWORK_FIELDS = {'artwork_approved', 'artwork_approved_by',
                      'artwork_approved_at'}

    def write(self, vals):
        # Gate authorization: upstream sale ACLs let salespeople write MOs
        # of their own orders, but artwork release is a production decision.
        if (set(vals) & self.ARTWORK_FIELDS
                and not self.env.su
                and not self.env.user.has_group(
                    'printing_core.group_printing_production')):
            raise UserError(self.env._(
                "Only production users can change the artwork approval "
                "gate."))
        return super().write(vals)

    def action_approve_artwork(self):
        if not self.env.user.has_group(
                'printing_core.group_printing_production'):
            raise UserError(self.env._(
                "Only production users can approve artwork for "
                "production."))
        for production in self:
            production.write({
                'artwork_approved': True,
                'artwork_approved_by': self.env.user.id,
                'artwork_approved_at': fields.Datetime.now(),
            })
            production.message_post(body=self.env._(
                "Artwork approved by %(user)s", user=self.env.user.name))
        return True

    def _check_artwork_gate(self):
        for production in self:
            if (production.is_printing_job and production.artwork_required
                    and not production.artwork_approved):
                raise UserError(self.env._(
                    "Job %(job)s cannot start production: the artwork has "
                    "not been approved yet.",
                    job=production.job_code or production.name))

    def action_start(self):
        self._check_artwork_gate()
        return super().action_start()

    # ------------------------------------------------------------------
    # Backorder propagation (spike §J row 6 + runtime discovery #5)
    # ------------------------------------------------------------------

    def _get_backorder_mo_vals(self):
        vals = super()._get_backorder_mo_vals()
        vals.update({
            'is_printing_job': self.is_printing_job,
            'job_code': self.job_code,
            'printing_spec_id': self.printing_spec_id.id,
            'printing_estimate_option_id': self.printing_estimate_option_id.id,
            'artwork_required': self.artwork_required,
            'artwork_approved': self.artwork_approved,
            'artwork_approved_by': self.artwork_approved_by.id,
            'artwork_approved_at': self.artwork_approved_at,
        })
        return vals

    # ------------------------------------------------------------------
    # Snapshot lifecycle
    # ------------------------------------------------------------------

    def button_mark_done(self):
        result = super().button_mark_done()
        for production in self.filtered(
                lambda p: p.is_printing_job and p.state == 'done'):
            # Archive the snapshot once the job chain is finished so it
            # cannot be reused as a live BoM (history stays browsable).
            group_productions = production.production_group_id.production_ids
            if all(p.state in ('done', 'cancel') for p in group_productions):
                production.bom_id.with_context(
                    printing_generator=True).active = False
            production.printing_estimate_option_id.estimate_id \
                ._fire_printing_event('printing.job.completed',
                                      {'job': production.job_code})
        return result

    # ------------------------------------------------------------------
    # Job cost summary
    # ------------------------------------------------------------------

    @api.depends(
        'printing_estimate_option_id.line_ids.amount',
        'move_raw_ids.value', 'move_raw_ids.state',
        'workorder_ids.duration', 'workorder_ids.workcenter_id.costs_hour',
        'scrap_ids.state', 'scrap_ids.move_ids.value',
        'outsource_po_line_ids.price_subtotal',
        'outsource_po_line_ids.order_id.state',
        'outsource_po_line_ids.invoice_lines.move_id.state',
        'sale_line_id.invoice_lines.move_id.state',
        'sale_line_id.invoice_lines.price_subtotal',
        'state')
    def _compute_job_costs(self):
        for production in self:
            # Narrow privileged read: a user allowed to read the job may
            # see its cost rollup without needing ACLs on every underlying
            # document (moves, bills, invoice lines). Read-only aggregation.
            privileged = production.sudo()
            planned = privileged._planned_cost_by_bucket()
            actual = privileged._actual_cost_by_bucket()
            option = privileged.printing_estimate_option_id
            overhead_pct = (option.estimate_id.overhead_pct
                            if option else 0.0)
            actual_subtotal = (actual['material'] + actual['machine']
                               + actual['finishing'] + actual['outsource']
                               + actual['waste'])
            actual_overhead = actual_subtotal * overhead_pct / 100.0

            production.planned_material_cost = planned['material']
            production.planned_machine_cost = planned['machine']
            production.planned_finishing_cost = planned['finishing']
            production.planned_outsource_cost = planned['outsource']
            production.planned_overhead_cost = planned['overhead']
            production.planned_total_cost = (
                option.planned_cost if option else 0.0)
            production.planned_revenue = (
                option.price_total if option else 0.0)
            production.actual_material_cost = actual['material']
            production.actual_machine_cost = actual['machine']
            production.actual_finishing_cost = actual['finishing']
            production.actual_outsource_cost = actual['outsource']
            production.actual_waste_cost = actual['waste']
            production.actual_overhead_cost = actual_overhead
            production.actual_total_cost = actual_subtotal + actual_overhead
            production.actual_revenue = actual['revenue']
            production.planned_margin = (
                production.planned_revenue - production.planned_total_cost)
            production.actual_margin = (
                production.actual_revenue - production.actual_total_cost)
            production.cost_variance = (
                production.actual_total_cost - production.planned_total_cost)
            production.planned_margin_pct = (
                production.planned_margin / production.planned_revenue * 100
                if production.planned_revenue else 0.0)
            production.actual_margin_pct = (
                production.actual_margin / production.actual_revenue * 100
                if production.actual_revenue else 0.0)
            variance_pct = (
                production.cost_variance / production.planned_total_cost * 100
                if production.planned_total_cost else 0.0)
            if not production.planned_total_cost:
                production.cost_variance_label = ''
            elif production.cost_variance < 0:
                production.cost_variance_label = self.env._(
                    "Favorable — %(pct).1f%% under plan", pct=-variance_pct)
            elif production.cost_variance > 0:
                production.cost_variance_label = self.env._(
                    "Unfavorable — %(pct).1f%% over plan", pct=variance_pct)
            else:
                production.cost_variance_label = self.env._("On plan")
            production.variance_driver = production._variance_driver(
                planned, actual)

    def _variance_driver(self, planned, actual):
        """Category with the largest |actual − planned| gap (presentation)."""
        labels = {
            'material': self.env._('Materials'),
            'machine': self.env._('Printing / Machine'),
            'finishing': self.env._('Finishing / Packing'),
            'outsource': self.env._('Outsource'),
            'waste': self.env._('Waste / Scrap'),
        }
        gaps = {key: abs(actual.get(key, 0.0) - planned.get(key, 0.0))
                for key in labels}
        driver = max(gaps, key=gaps.get)
        if not gaps[driver]:
            return ''
        return labels[driver]

    @api.depends('planned_total_cost')
    def _compute_job_cost_table_html(self):
        from markupsafe import Markup, escape
        from odoo.tools.misc import format_amount
        _ = self.env._
        for production in self:
            currency = production.currency_id or self.env.company.currency_id
            money = lambda v: format_amount(self.env, v, currency)  # noqa: E731
            rows = production.get_job_cost_rows()
            body = Markup('').join(
                Markup('<tr><td>%(name)s</td>'
                       '<td class="text-end">%(planned)s</td>'
                       '<td class="text-end">%(actual)s</td>'
                       '<td class="text-end %(cls)s">%(variance)s</td></tr>')
                % {'name': escape(row['name']),
                   'planned': money(row['planned']),
                   'actual': money(row['actual']),
                   'variance': money(row['variance']),
                   'cls': ('text-success' if row['variance'] < 0
                           else 'text-danger' if row['variance'] > 0 else '')}
                for row in rows)
            total = Markup(
                '<tr class="fw-bold border-top"><td>%(label)s</td>'
                '<td class="text-end">%(planned)s</td>'
                '<td class="text-end">%(actual)s</td>'
                '<td class="text-end %(cls)s">%(variance)s</td></tr>') % {
                'label': _('Total Cost'),
                'planned': money(production.planned_total_cost),
                'actual': money(production.actual_total_cost),
                'variance': money(production.cost_variance),
                'cls': ('text-success' if production.cost_variance < 0
                        else 'text-danger'
                        if production.cost_variance > 0 else ''),
            }
            production.job_cost_table_html = Markup(
                '<table class="table table-sm mb-1">'
                '<thead><tr><th>%(category)s</th>'
                '<th class="text-end">%(planned)s</th>'
                '<th class="text-end">%(actual)s</th>'
                '<th class="text-end">%(variance)s</th></tr></thead>'
                '<tbody>%(body)s%(total)s</tbody></table>'
                '<div class="text-muted small">%(waste_note)s</div>') % {
                'category': _('Cost Category'),
                'planned': _('Planned'),
                'actual': _('Actual'),
                'variance': _('Variance'),
                'body': body,
                'total': total,
                'waste_note': _(
                    'Planned spoilage is already included in the planned '
                    'material and process quantities; the Waste row shows '
                    'additional recorded scrap only (no double counting).'),
            }

    def _planned_cost_by_bucket(self):
        self.ensure_one()
        buckets = {'material': 0.0, 'machine': 0.0, 'finishing': 0.0,
                   'outsource': 0.0, 'overhead': 0.0}
        for line in self.printing_estimate_option_id.line_ids:
            if line.section == 'material':
                buckets['material'] += line.amount
            elif line.section in MACHINE_SECTIONS:
                buckets['machine'] += line.amount
            elif line.section in ('finishing', 'packing'):
                buckets['finishing'] += line.amount
            elif line.section in ('outsource', 'delivery'):
                buckets['outsource'] += line.amount
            elif line.section == 'overhead':
                buckets['overhead'] += line.amount
        return buckets

    def _actual_cost_by_bucket(self):
        """Relational joins only — the MO is the primary key (docs/JOB_COSTING.md)."""
        self.ensure_one()
        buckets = {'material': 0.0, 'machine': 0.0, 'finishing': 0.0,
                   'outsource': 0.0, 'waste': 0.0, 'revenue': 0.0}
        # Raw materials: done raw moves valued at move level (v19 valuation).
        for move in self.move_raw_ids.filtered(lambda m: m.state == 'done'):
            buckets['material'] += abs(move.value)
        # Machine/finishing: real work-order minutes × work-center rate,
        # split by the semantic process snapshot on the operation.
        for workorder in self.workorder_ids:
            cost = workorder._cal_cost()
            category = (workorder.operation_id.printing_process_id.category
                        or 'finishing')
            bucket = 'machine' if category in MACHINE_SECTIONS else 'finishing'
            buckets[bucket] += cost
        # Scrap traced to this job.
        for scrap in self.scrap_ids.filtered(lambda s: s.state == 'done'):
            move = scrap.move_ids.filtered(lambda m: m.state == 'done')
            value = sum(abs(m.value) for m in move)
            if not value:
                value = (scrap.scrap_qty
                         * scrap.product_id.standard_price)
            buckets['waste'] += value
        # Outsourced cost: posted vendor bills of job-linked PO lines;
        # confirmed-but-unbilled POs are reported at PO value (approximation,
        # labelled in the report).
        for po_line in self.outsource_po_line_ids:
            billed = sum(
                line.price_subtotal
                for line in po_line.invoice_lines
                if line.move_id.state == 'posted')
            if billed:
                buckets['outsource'] += billed
            elif po_line.order_id.state in ('purchase', 'done'):
                buckets['outsource'] += po_line.price_subtotal
        # Revenue: posted customer invoice/refund lines of the linked sale
        # line, in COMPANY currency (accounting balance; income is credit,
        # hence the sign flip). Costs above are company-currency too.
        for invoice_line in self.sale_line_id.invoice_lines:
            if (invoice_line.move_id.state == 'posted'
                    and invoice_line.move_id.move_type in
                    ('out_invoice', 'out_refund')):
                buckets['revenue'] -= invoice_line.balance
        return buckets

    def get_job_cost_rows(self):
        """Rows for the Job Cost Summary report/screen."""
        self.ensure_one()
        rows = [
            (self.env._('Materials'), self.planned_material_cost,
             self.actual_material_cost),
            (self.env._('Printing / Machine'), self.planned_machine_cost,
             self.actual_machine_cost),
            (self.env._('Finishing / Packing'), self.planned_finishing_cost,
             self.actual_finishing_cost),
            (self.env._('Outsource'), self.planned_outsource_cost,
             self.actual_outsource_cost),
            (self.env._('Waste / Scrap'), 0.0, self.actual_waste_cost),
            (self.env._('Overhead (policy)'), self.planned_overhead_cost,
             self.actual_overhead_cost),
        ]
        return [
            {'name': name, 'planned': planned, 'actual': actual,
             'variance': actual - planned}
            for name, planned, actual in rows
        ]

    def action_view_outsource_pos(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Outsourced Work'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.outsource_po_line_ids.order_id.ids)],
        }


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    def button_start(self, raise_on_invalid_state=False):
        self.production_id._check_artwork_gate()
        return super().button_start(
            raise_on_invalid_state=raise_on_invalid_state)
