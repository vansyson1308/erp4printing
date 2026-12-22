# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Print Job = extended mrp.production + relational-first job costing.

Cost layers (kept deliberately distinct — docs/JOB_COSTING.md):
* planned        = committed estimate option snapshot;
* actual         = documents relationally owned by this MO;
* managerial     = actual + configured overhead allocation (summary only);
* accounting     = native stock/MRP valuation (untouched here).
"""
from odoo import api, fields, models
from odoo.tools.misc import formatLang
from odoo.exceptions import UserError

MACHINE_SECTIONS = ('prepress', 'printing')

# Costs, revenue and margins are for whoever prices the work. Operators and
# salespeople without this role still use the job, but cannot read (screen,
# report, export or RPC) what it earns.
JOB_COST_GROUPS = 'printing_core.group_printing_estimator'


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    is_printing_job = fields.Boolean(readonly=True, copy=False)
    job_code = fields.Char(readonly=True, copy=False, index='btree_not_null')
    printing_spec_id = fields.Many2one(
        'printing.spec', readonly=True, copy=False)
    printing_estimate_option_id = fields.Many2one(
        'printing.estimate.option', readonly=True, copy=False,
        index='btree_not_null')
    # Searched from every sale order that shows its print jobs.
    sale_line_id = fields.Many2one(index='btree_not_null')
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
    job_order_name = fields.Char(
        related='sale_line_id.order_id.name', string='Job Order')
    job_status_label = fields.Char(
        compute='_compute_job_status_label', string='Job Status')
    job_quantity_display = fields.Char(
        compute='_compute_job_quantity_display', string='Job Quantity')
    job_due_display = fields.Char(
        compute='_compute_job_due_display', string='Job Due Date')

    @api.depends('product_qty')
    @api.depends_context('lang')
    def _compute_job_quantity_display(self):
        for production in self:
            production.job_quantity_display = self._format_number(
                production.product_qty)

    job_short_quantity = fields.Float(
        compute='_compute_job_short_quantity', digits='Product Unit',
        string='Short Quantity',
        help="Ordered copies this job will not deliver: its parts are closed "
             "or cancelled and nobody is producing the rest.")
    job_short_note = fields.Char(
        compute='_compute_job_short_quantity', string='Short Quantity Note')

    @api.depends(
        'printing_estimate_option_id.quantity',
        'printing_estimate_option_id.printing_job_ids.state',
        'printing_estimate_option_id.printing_job_ids.product_uom_qty',
        'printing_estimate_option_id.printing_job_ids.qty_produced')
    @api.depends_context('lang')
    def _compute_job_short_quantity(self):
        for production in self:
            production.job_short_quantity = 0.0
            production.job_short_note = ''
            # sudo: shop-floor users without a printing role open jobs too.
            job = production.sudo()
            option = job.printing_estimate_option_id
            if not option:
                continue
            parts = option.printing_job_ids.filtered(
                lambda p: p.state != 'cancel')
            if parts and (job._origin or job) not in parts:
                continue  # cancelled part; the others carry the job
            short = option._get_uncovered_quantity()
            if job.product_id.uom_id.compare(short, 0.0) > 0:
                production.job_short_quantity = short
                production.job_short_note = self.env._(
                    "%(missing)s of %(ordered)s not produced",
                    missing=formatLang(self.env, short, digits=0),
                    ordered=formatLang(self.env, option.quantity, digits=0))

    @api.depends('date_deadline')
    @api.depends_context('lang', 'tz')
    def _compute_job_due_display(self):
        # Header presentation: a due DATE, not the scheduling timestamp
        # (the native datetime stays editable in the Job group below).
        from odoo.tools.misc import format_date
        for production in self:
            production.job_due_display = format_date(
                self.env, production.date_deadline,
                # Translators: a date pattern, 'dd/MM/y' gives 15/01/2026.
                date_format=self.env._('d MMM y'))

    @api.depends('state')
    @api.depends_context('lang')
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
    # compute_sudo: people open jobs without rights on the documents behind
    # them (estimators on purchase orders, operators on invoices). Counting
    # or assigning those records as them refused the whole form.
    outsource_po_count = fields.Integer(
        compute='_compute_outsource_po_count', compute_sudo=True)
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

    @api.depends('sale_line_id.order_id.order_line.is_downpayment',
                 'sale_line_id.order_id.order_line.invoice_lines.move_id')
    def _compute_job_document_counts(self):
        for production in self:
            order = production.sudo().sale_line_id.order_id
            deliveries = order.picking_ids.filtered(
                lambda p: p.picking_type_code == 'outgoing')
            lines = production.sudo().sale_line_id
            lines |= order.order_line.filtered('is_downpayment')
            invoices = lines.invoice_lines.move_id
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
    planned_material_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_machine_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_finishing_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_outsource_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_overhead_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_total_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    planned_revenue = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Planned Revenue (committed price)')
    actual_material_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_machine_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_finishing_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_outsource_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_waste_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_overhead_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_total_cost = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_revenue = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Revenue (posted invoices)')
    job_is_invoiced = fields.Boolean(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Job Invoiced',
        help="All copies of the job are on posted customer invoices. A down "
             "payment, or an invoice for a part of them, is revenue, but no "
             "result can be read from it yet.")
    planned_margin = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    actual_margin = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS)
    cost_variance = fields.Monetary(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Cost Variance (Actual − Plan)',
        help="Actual total cost minus planned total cost. Negative means "
             "the job cost LESS than planned (favorable).")
    planned_margin_pct = fields.Float(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Planned Margin %')
    actual_margin_pct = fields.Float(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Actual Margin %')
    cost_variance_label = fields.Char(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Variance Assessment')
    variance_driver = fields.Char(
        compute='_compute_job_costs', groups=JOB_COST_GROUPS,
        string='Largest Variance Driver')
    job_cost_table_html = fields.Html(
        compute='_compute_job_cost_table_html', sanitize=False,
        groups=JOB_COST_GROUPS,
        string='Cost Comparison')

    @api.depends('outsource_po_line_ids')
    def _compute_outsource_po_count(self):
        for production in self:
            production.outsource_po_count = len(
                production.outsource_po_line_ids.order_id)

    # ------------------------------------------------------------------
    # Which form opens a print job
    # ------------------------------------------------------------------

    @api.model
    def _get_printing_job_view_id(self, view_id):
        """The Print Job form is built on the manufacturing form, which reads
        capacities, transfers, lots... Whoever has no manufacturing rights
        gets the read-only summary instead, wherever a job is opened."""
        ref = self.env['ir.model.data']._xmlid_to_res_id
        if (view_id
                and view_id == ref('printing_production.printing_job_form')
                and not self.env.user.has_group('mrp.group_mrp_user')):
            return (ref('printing_production.printing_job_form_summary')
                    or view_id)
        return view_id

    @api.model
    def _get_view(self, view_id=None, view_type='form', **options):
        return super()._get_view(
            self._get_printing_job_view_id(view_id), view_type, **options)

    @api.model
    def _get_view_cache_key(self, view_id=None, view_type='form', **options):
        # The cache is shared by all users: key on the view really served.
        return super()._get_view_cache_key(
            self._get_printing_job_view_id(view_id), view_type, **options)

    def _compute_sale_order_count(self):
        # sudo: salespeople limited to their own orders open the jobs of
        # others too; upstream reads the order of the job as them.
        return super(
            MrpProduction, self.sudo())._compute_sale_order_count()

    # ------------------------------------------------------------------
    # Gates
    # ------------------------------------------------------------------

    # Written by the job generator and by upstream backorders (both sudo).
    # readonly=True only protects the screen: salespeople and operators may
    # write manufacturing orders over RPC, and could switch the gate off or
    # hang a job under another estimate.
    JOB_IDENTITY_FIELDS = {
        'is_printing_job', 'job_code', 'printing_spec_id',
        'printing_estimate_option_id', 'artwork_required',
        'artwork_approved_by', 'artwork_approved_at'}

    @api.model_create_multi
    def create(self, vals_list):
        productions = super().create(vals_list)
        if not self.env.su:
            # Checked on the records: context defaults count as well.
            for name in (*self.JOB_IDENTITY_FIELDS, 'artwork_approved'):
                if any(productions.mapped(name)):
                    self._raise_job_identity_error()
        return productions

    def write(self, vals):
        if not self.env.su:
            if (set(vals) & self.JOB_IDENTITY_FIELDS
                    or 'sale_line_id' in vals
                    and any(self.mapped('is_printing_job'))):
                self._raise_job_identity_error()
            # Gate authorization: upstream sale ACLs let salespeople write
            # MOs of their own orders, but artwork release is a production
            # decision.
            if 'artwork_approved' in vals:
                self._check_artwork_rights()
        if 'artwork_approved' in vals:
            approved = vals['artwork_approved']
            if not approved:
                self._check_artwork_withdrawal()
            vals = {
                'artwork_approved_by': self.env.uid if approved else False,
                'artwork_approved_at': (
                    fields.Datetime.now() if approved else False),
                **vals,
            }
        # Producing a quantity starts the job without any start button.
        if (vals.get('qty_producing')
                or vals.get('state') in ('progress', 'to_close', 'done')):
            self._check_artwork_gate()
        return super().write(vals)

    def _raise_job_identity_error(self):
        raise UserError(self.env._(
            "The identity of a print job (code, specification, estimate, "
            "order, artwork requirement) is set when its order is confirmed "
            "and cannot be changed."))

    def _check_artwork_rights(self):
        if not self.env.user.has_group(
                'printing_core.group_printing_production'):
            raise UserError(self.env._(
                "Only production users can change the artwork approval "
                "gate."))

    def _check_artwork_withdrawal(self):
        for production in self:
            if (production.artwork_approved
                    and production.state not in ('draft', 'confirmed')):
                raise UserError(self.env._(
                    "The artwork approval of job %(job)s can no longer "
                    "be withdrawn: production has already started.",
                    job=production.job_code or production.name))

    def _get_job_parts(self, states):
        """MOs of the same jobs in the given states. The artwork is one for
        the whole job, however often it was split into backorders."""
        # sudo: production users only need rights on the jobs themselves.
        parts = self.sudo().printing_estimate_option_id.printing_job_ids
        return parts.filtered(
            lambda p: p.state in states).with_env(self.env)

    def action_approve_artwork(self):
        self._check_artwork_rights()
        # A part whose paper is already issued counts as in progress.
        others = self._get_job_parts(
            ('draft', 'confirmed', 'progress', 'to_close'))
        for production in self | others.filtered(
                lambda p: not p.artwork_approved):
            production.artwork_approved = True
            production.message_post(body=self.env._(
                "Artwork approved by %(user)s", user=self.env.user.name))
        return True

    def action_revoke_artwork(self):
        """Withdraw the approval, e.g. when the customer sends new files.

        Parts already on the press or finished keep theirs.
        """
        self._check_artwork_rights()
        others = self._get_job_parts(('draft', 'confirmed'))
        for production in (self | others).filtered('artwork_approved'):
            production.artwork_approved = False
            production.message_post(body=self.env._(
                "Artwork approval withdrawn by %(user)s",
                user=self.env.user.name))
        return True

    def _check_artwork_gate(self):
        """Raise for unapproved artwork.

        Called where a job really starts or ends, whatever button, wizard or
        RPC call got there: the work-order state (MrpWorkorder.write), the
        produced quantity and state (write above) and the closing flow,
        which is checked early so that nobody answers the consumption or
        backorder wizard first. Issuing paper to an unapproved job stays
        possible on purpose.
        """
        for production in self:
            if (production.is_printing_job and production.artwork_required
                    and not production.artwork_approved):
                raise UserError(self.env._(
                    "Job %(job)s cannot start production: the artwork has "
                    "not been approved yet.",
                    job=production.job_code or production.name))

    # ------------------------------------------------------------------
    # Due date
    # ------------------------------------------------------------------

    def _update_job_due_date(self, due_date):
        """Follow a new delivery date of the sale order."""
        for production in self.filtered(
                lambda p: p.state not in ('done', 'cancel')
                and (p.date_deadline or False) != (due_date or False)):
            if due_date:
                # Upstream recomputes the MO deadline from its finished
                # moves (e.g. on a backorder), so they must agree. Moves
                # cannot take an empty deadline.
                production.move_finished_ids.filtered(
                    lambda m: m.state not in ('done', 'cancel')
                ).date_deadline = due_date
            production.date_deadline = due_date
            production.message_post(body=self.env._(
                "Due date changed with the delivery date of order "
                "%(order)s: %(date)s",
                order=production.sale_line_id.order_id.name,
                date=production.job_due_display or self.env._("none")))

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
        self._check_artwork_gate()
        result = super().button_mark_done()
        done = self.filtered(lambda p: p.is_printing_job and p.state == 'done')
        done._archive_finished_snapshots()
        for production in done:
            # sudo: operators complete jobs but cannot read estimates.
            production.sudo().printing_estimate_option_id.estimate_id \
                ._fire_printing_event('printing.job.completed',
                                      {'job': production.job_code})
        return result

    def _action_cancel(self):
        jobs = self.filtered(
            lambda p: p.is_printing_job and p.state not in ('done', 'cancel'))
        result = super()._action_cancel()
        jobs._archive_finished_snapshots()
        jobs.filtered(
            lambda p: p.state == 'cancel')._cancel_outsourced_work()
        return result

    def _archive_finished_snapshots(self):
        """Archive the snapshot once the job chain is finished so it cannot
        be reused as a live BoM (history stays browsable)."""
        # sudo: manufacturing users complete and cancel jobs but have no
        # write access to bills of materials.
        for production in self.sudo():
            chain = production.production_group_id.production_ids or production
            if all(p.state in ('done', 'cancel') for p in chain):
                production.bom_id.filtered(
                    'is_printing_snapshot').active = False

    def _cancel_outsourced_work(self):
        """Withdraw the vendor requests of a job cancelled as a whole.

        Requests that are not confirmed yet are cancelled. A confirmed order
        is a commitment to the vendor that only purchasing can end, so it
        gets an activity instead.
        """
        for option in self.sudo().printing_estimate_option_id:
            if any(job.state != 'cancel' for job in option.printing_job_ids):
                continue  # a backorder still needs the outsourced work
            lines = option.printing_job_ids.outsource_po_line_ids
            for order in lines.order_id:
                job_code = (order.order_line & lines).printing_job_id[:1].job_code
                if order.state in ('draft', 'sent', 'to approve'):
                    if order.order_line.filtered(
                            lambda l: not l.display_type) <= lines:
                        order.button_cancel()
                    else:  # shared with other work: drop this job only
                        (order.order_line & lines).unlink()
                    order.message_post(body=self.env._(
                        "Print job %(job)s was cancelled; its outsourced "
                        "work is no longer needed.", job=job_code))
                elif order.state == 'purchase':
                    order.activity_schedule(
                        'mail.mail_activity_data_warning',
                        user_id=order._get_printing_purchaser().id,
                        note=self.env._(
                            "Print job %(job)s was cancelled but this order "
                            "is already confirmed. Agree the cancellation "
                            "with the vendor.", job=job_code))

    def _pre_action_split_merge_hook(self, merge=False, split=False):
        if merge and any(p.is_printing_job for p in self):
            # Upstream builds a new MO from product and BoM only: the result
            # would have no job code, estimate, artwork gate or cost link.
            raise UserError(self.env._("Print jobs cannot be merged."))
        return super()._pre_action_split_merge_hook(merge=merge, split=split)

    # ------------------------------------------------------------------
    # Job cost summary
    # ------------------------------------------------------------------

    def _get_job_quantity(self):
        """Copies this part made or is going to make, in the product's unit."""
        self.ensure_one()
        if self.state == 'done':
            return self.product_uom_id._compute_quantity(
                self.qty_produced, self.product_id.uom_id)
        return self.product_uom_qty

    def _get_live_job_parts(self):
        """The MOs that carry the job: without the cancelled ones, if any
        other is left. Empty when not generated from an estimate."""
        self.ensure_one()
        parts = (self._origin or self).printing_estimate_option_id \
            .printing_job_ids
        return parts.filtered(lambda p: p.state != 'cancel') or parts

    def _get_job_share(self):
        """Part of the committed job this MO stands for (0.0 to 1.0).

        A job split into backorders is several MOs, but it was sold,
        estimated and outsourced once. Each live MO takes its share by
        planned quantity, so the shares always add up to one job. Upstream
        lowers the quantity of the closed MO to what it produced, which
        makes the share follow the real split.
        """
        self.ensure_one()
        job = self._origin or self
        siblings = self._get_live_job_parts()
        if not siblings:
            return 1.0  # not generated from an estimate
        if job not in siblings:
            return 0.0  # cancelled part; the others carry the whole job
        total = sum(siblings.mapped('product_uom_qty'))
        return job.product_uom_qty / total if total else 1.0 / len(siblings)

    @api.depends(
        'printing_estimate_option_id.line_ids.amount',
        'printing_estimate_option_id.currency_id',
        'company_id.currency_id', 'sale_line_id.order_id.date_order',
        'printing_estimate_option_id.printing_job_ids.product_uom_qty',
        'printing_estimate_option_id.printing_job_ids.qty_produced',
        'printing_estimate_option_id.printing_job_ids.state',
        'state', 'move_raw_ids.value', 'move_raw_ids.state',
        'workorder_ids.duration', 'workorder_ids.costs_hour',
        'workorder_ids.workcenter_id.costs_hour',
        'scrap_ids.state', 'scrap_ids.move_ids.value',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.price_subtotal',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.product_qty',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.order_id.state',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.order_id.currency_rate',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.invoice_lines.parent_state',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.invoice_lines.balance',
        'printing_estimate_option_id.printing_job_ids'
        '.outsource_po_line_ids.invoice_lines.quantity',
        'sale_line_id.invoice_lines.parent_state',
        'sale_line_id.invoice_lines.balance',
        'sale_line_id.invoice_lines.amount_currency',
        'sale_line_id.invoice_lines.quantity',
        'sale_line_id.qty_delivered', 'sale_line_id.move_ids.state',
        'sale_line_id.price_subtotal',
        'sale_line_id.order_id.amount_untaxed',
        'sale_line_id.order_id.order_line.is_downpayment',
        'sale_line_id.order_id.order_line.invoice_lines.parent_state',
        'sale_line_id.order_id.order_line.invoice_lines.balance',
        'job_short_note', 'state')
    @api.depends_context('lang')
    def _compute_job_costs(self):
        for production in self:
            # Narrow privileged read: a user allowed to read the job may
            # see its cost rollup without needing ACLs on every underlying
            # document (moves, bills, invoice lines). Read-only aggregation.
            privileged = production.sudo()
            planned = privileged._planned_cost_by_bucket()
            actual = privileged._actual_cost_by_bucket()
            option = privileged.printing_estimate_option_id
            share = privileged._get_job_share()
            rate = privileged._get_planned_currency_rate()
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
                option.planned_cost * share * rate if option else 0.0)
            production.planned_revenue = (
                option.price_total * share * rate if option else 0.0)
            production.actual_material_cost = actual['material']
            production.actual_machine_cost = actual['machine']
            production.actual_finishing_cost = actual['finishing']
            production.actual_outsource_cost = actual['outsource']
            production.actual_waste_cost = actual['waste']
            production.actual_overhead_cost = actual_overhead
            production.actual_total_cost = actual_subtotal + actual_overhead
            production.actual_revenue = actual['revenue']
            production.job_is_invoiced = privileged._is_job_invoiced()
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
            variance_pct = formatLang(
                self.env,
                abs(production.cost_variance / production.planned_total_cost
                    * 100) if production.planned_total_cost else 0.0,
                digits=1)
            if not production.planned_total_cost:
                production.cost_variance_label = ''
            elif production.job_short_quantity:
                # The plan is for the full order: printing less is no saving.
                values = {'pct': variance_pct,
                          'short': production.job_short_note}
                production.cost_variance_label = (
                    self.env._("Unfavorable — %(pct)s%% over plan with "
                               "%(short)s", **values)
                    if production.cost_variance > 0 else
                    self.env._("Short quantity — %(short)s; cost is "
                               "%(pct)s%% under the full plan", **values))
            elif production.cost_variance < 0 and production.state != 'done':
                # Costs are still to come: nothing is saved yet.
                production.cost_variance_label = self.env._(
                    "Not completed — costs so far are %(pct)s%% under plan",
                    pct=variance_pct)
            elif production.cost_variance < 0:
                production.cost_variance_label = self.env._(
                    "Favorable — %(pct)s%% under plan", pct=variance_pct)
            elif production.cost_variance > 0:
                production.cost_variance_label = self.env._(
                    "Unfavorable — %(pct)s%% over plan", pct=variance_pct)
            else:
                production.cost_variance_label = self.env._("On plan")
            production.variance_driver = (
                production._variance_driver(planned, actual)
                if production.state == 'done' or production.cost_variance > 0
                else '')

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

    @api.depends('planned_total_cost', 'job_short_quantity', 'state')
    @api.depends_context('lang')
    def _compute_job_cost_table_html(self):
        from markupsafe import Markup, escape
        from odoo.tools.misc import format_amount
        _ = self.env._
        for production in self:
            currency = production.currency_id or self.env.company.currency_id
            money = lambda v: format_amount(self.env, v, currency)  # noqa: E731
            rows = production.get_job_cost_rows()
            # Spending less because less was printed, or because the job is
            # still running, is not a success.
            saving = ('text-success' if production.state == 'done'
                      and not production.job_short_quantity else '')
            body = Markup('').join(
                Markup('<tr><td>%(name)s</td>'
                       '<td class="text-end">%(planned)s</td>'
                       '<td class="text-end">%(actual)s</td>'
                       '<td class="text-end %(cls)s">%(variance)s</td></tr>')
                % {'name': escape(row['name']),
                   'planned': money(row['planned']),
                   'actual': money(row['actual']),
                   'variance': money(row['variance']),
                   'cls': (saving if row['variance'] < 0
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
                'cls': (saving if production.cost_variance < 0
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

    def _get_planned_currency_rate(self):
        """Factor from the currency of the estimate to the company currency,
        in which the actual costs and the revenue are booked.

        At the rate of the order date: that day the commitment was made, and
        a plan that moved with the daily rate could not be compared with.
        """
        self.ensure_one()
        currency = self.printing_estimate_option_id.currency_id
        company = self.company_id
        if not currency or currency == company.currency_id:
            return 1.0
        ordered = (self.sale_line_id.order_id.date_order
                   or self.create_date or fields.Datetime.now())
        return currency._get_conversion_rate(
            currency, company.currency_id, company, ordered.date())

    def _get_job_invoice_lines(self):
        """Posted customer invoice and credit note lines of the job, without
        the invoices that were credited in full again."""
        self.ensure_one()
        posted = self.sale_line_id.invoice_lines.filtered(
            lambda l: l.parent_state == 'posted'
            and l.move_id.move_type in ('out_invoice', 'out_refund'))

        def is_credited(lines):
            # In the currency of the invoice: at another rate the credit
            # note leaves a residue in company currency.
            return ('out_refund' in lines.move_id.mapped('move_type')
                    and lines.currency_id[:1].is_zero(
                        sum(lines.mapped('amount_currency'))))

        standing = posted.browse()
        for lines in posted.grouped(
                lambda l: l.move_id.reversed_entry_id or l.move_id).values():
            if not is_credited(lines):
                standing |= lines
        # A credit note made by hand does not name its invoice.
        return posted.browse() if is_credited(standing) else standing

    def _get_invoiced_copies(self):
        """Copies on the standing invoices, in the unit of the product.

        A credit note at the invoiced price takes copies back, e.g. to invoice
        them again corrected. Any other one is a discount: it lowers the
        amount, not the number of invoiced copies.
        """
        self.ensure_one()
        uom = self.product_id.uom_id
        lines = [
            (line.move_id.move_type, line.currency_id, abs(line.amount_currency),
             line.product_uom_id._compute_quantity(line.quantity, uom))
            for line in self._get_job_invoice_lines() if line.quantity]
        invoices = [line for line in lines if line[0] == 'out_invoice']
        copies = sum(quantity for _type, _cur, _amount, quantity in invoices)
        for move_type, currency, credit, quantity in lines:
            if move_type == 'out_refund' and any(
                    invoiced_in == currency and abs(
                        credit - amount / invoiced * quantity)
                    <= currency.rounding
                    for _type, invoiced_in, amount, invoiced in invoices):
                copies -= quantity
        return max(copies, 0.0)

    def _get_revenue_share(self):
        """(part of the invoiced revenue that belongs to this MO, whether its
        copies are invoiced so that a result can be read).

        Once the whole job is invoiced, revenue is shared like the cost.
        Before that, the invoiced copies are those of the completed parts,
        oldest first: spread over parts still to be made, 40% of the price
        would become 16% next to 40% of the cost.
        """
        self.ensure_one()
        uom = self.product_id.uom_id
        invoiced = self._get_invoiced_copies()
        if not invoiced:
            return self._get_job_share(), False
        job = self._origin or self
        parts = self._get_live_job_parts() or job
        expected = min(sum(part._get_job_quantity() for part in parts),
                       self.printing_estimate_option_id.quantity)
        sale_line = self.sale_line_id
        if sale_line.qty_delivered and all(
                move.state in ('done', 'cancel')
                for move in sale_line.move_ids):
            # A few copies less were delivered and no more will follow.
            expected = min(expected, sale_line.product_uom_id._compute_quantity(
                sale_line.qty_delivered, uom))
        if uom.compare(invoiced, expected) >= 0:
            return self._get_job_share(), True
        left = invoiced
        for part in parts.sorted(lambda p: (p.state != 'done', p.id)):
            quantity = part._get_job_quantity()
            covered = min(quantity, left)
            if part == job:
                return covered / invoiced, uom.compare(covered, quantity) >= 0
            left -= covered
        return 0.0, False  # cancelled part

    def _is_job_invoiced(self):
        """Whether the copies of this MO, not just a down payment or a part
        of them, are on posted customer invoices."""
        return self._get_revenue_share()[1]

    def _planned_cost_by_bucket(self):
        self.ensure_one()
        buckets = {'material': 0.0, 'machine': 0.0, 'finishing': 0.0,
                   'outsource': 0.0, 'overhead': 0.0}
        share = self._get_job_share() * self._get_planned_currency_rate()
        for line in self.printing_estimate_option_id.line_ids:
            if line.section == 'material':
                buckets['material'] += line.amount * share
            elif line.section in MACHINE_SECTIONS:
                buckets['machine'] += line.amount * share
            elif line.section in ('finishing', 'packing'):
                buckets['finishing'] += line.amount * share
            elif line.section in ('outsource', 'delivery'):
                buckets['outsource'] += line.amount * share
            elif line.section == 'overhead':
                buckets['overhead'] += line.amount * share
        return buckets

    def _actual_cost_by_bucket(self):
        """Relational joins only — the MO is the primary key (docs/JOB_COSTING.md).

        Materials, time and waste belong to this MO; vendor cost and revenue
        belong to the whole job and are shared between its MOs.
        """
        self.ensure_one()
        share = self._get_job_share()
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
        # Scrap traced to this job. Scrapped finished goods are left out:
        # their paper and machine time are already in the rows above.
        for scrap in self.scrap_ids.filtered(
                lambda s: s.state == 'done'
                and s.product_id != self.product_id):
            move = scrap.move_ids.filtered(lambda m: m.state == 'done')
            value = sum(abs(m.value) for m in move)
            if not value:
                product = scrap.product_id.with_company(self.company_id)
                value = (scrap.product_uom_id._compute_quantity(
                    scrap.scrap_qty, product.uom_id)
                    * product.standard_price)
            buckets['waste'] += value
        # Outsourced cost: billed plus still on order, see
        # purchase.order.line._get_printing_job_cost().
        jobs = self.printing_estimate_option_id.printing_job_ids or self
        for po_line in jobs.outsource_po_line_ids:
            buckets['outsource'] += po_line._get_printing_job_cost() * share
        # Revenue: posted customer invoice/refund lines of the linked sale
        # line, in COMPANY currency (accounting balance; income is credit,
        # hence the sign flip). Costs above are company-currency too.
        buckets['revenue'] = (
            self._get_job_down_payment() * share
            - sum(self._get_job_invoice_lines().mapped('balance'))
            * self._get_revenue_share()[0])
        return buckets

    def _get_job_down_payment(self):
        """Posted down payments of the order not deducted yet, for the
        order line of this job, in company currency.

        A down payment is invoiced on an order line of its own. The final
        invoice shows the product line in full and deducts the down payment
        on that same line, so its balance returns to zero by itself.
        """
        self.ensure_one()
        order = self.sale_line_id.order_id
        if not order.amount_untaxed:
            return 0.0
        lines = order.order_line.filtered('is_downpayment').invoice_lines
        open_amount = -sum(lines.filtered(
            lambda l: l.parent_state == 'posted'
            and l.move_id.move_type in ('out_invoice', 'out_refund')
        ).mapped('balance'))
        return (open_amount * self.sale_line_id.price_subtotal
                / order.amount_untaxed)

    def get_job_cost_rows(self):
        """Rows for the Job Cost Summary report/screen.

        Callable over RPC; the field groups refuse users without the job
        cost role, here and in the printed report alike.
        """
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

    @api.model_create_multi
    def create(self, vals_list):
        workorders = super().create(vals_list)
        workorders.filtered(
            lambda w: w.state in ('progress', 'done')
        ).production_id._check_artwork_gate()
        return workorders

    def write(self, vals):
        # Start, finish, "mark as done", logged durations and drag-and-drop
        # all end up here.
        if vals.get('state') in ('progress', 'done'):
            self.production_id._check_artwork_gate()
        return super().write(vals)

    def _get_duration_expected(self, alternative_workcenter=False, ratio=1):
        """A snapshot operation carries the minutes of the WHOLE job.

        Upstream counts them as one full cycle for any smaller quantity, so
        each part of a split job would be planned, and when nobody logged
        time also costed, at the full machine time.
        """
        bom = self.production_bom_id
        if (alternative_workcenter or not self.operation_id
                or not self.workcenter_id or not bom.is_printing_snapshot):
            return super()._get_duration_expected(
                alternative_workcenter=alternative_workcenter, ratio=ratio)
        _capacity, setup, cleanup = self.workcenter_id._get_capacity(
            self.product_id, self.product_uom_id, bom.product_qty or 1)
        quantity = self.product_uom_id._compute_quantity(
            self.qty_producing or self.qty_production,
            bom.product_uom_id, round=False)
        return setup + cleanup + (
            self.operation_id.time_cycle * quantity / bom.product_qty
            * 100.0 / self.workcenter_id.time_efficiency)


class MrpWorkcenterProductivity(models.Model):
    _inherit = 'mrp.workcenter.productivity'

    # Machine time is production: logging it directly (time tab, RPC) must
    # not get around the start button.

    @api.model_create_multi
    def create(self, vals_list):
        logs = super().create(vals_list)
        logs.workorder_id.production_id._check_artwork_gate()
        return logs

    def write(self, vals):
        result = super().write(vals)
        if vals.get('workorder_id'):
            self.workorder_id.production_id._check_artwork_gate()
        return result
