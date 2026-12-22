# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import formatLang

from ..engine import pipeline
from ..engine.inputs import (
    ComponentInput, EngineConfig, FinishingInput, MaterialInput,
    ResourceInput, SpecInput, fingerprint, fingerprint_differs,
)
from ..engine.messages import format_number, message
from .engine_text import engine_text, rate_source_text

# Fields writable on non-draft estimates (audit/communication/links).
PROTECTED_STATES = ('approved', 'superseded', 'cancelled')
NON_DRAFT_WRITABLE = {
    'message_follower_ids', 'message_ids', 'activity_ids', 'website_message_ids',
    'external_system', 'external_reference', 'sync_state', 'last_sync_at',
    'sale_order_id',
    'state',  # guarded by printing.lifecycle.mixin
}


class PrintingEstimate(models.Model):
    """Versioned estimate. Approved estimates are immutable snapshots —
    the authoritative planned cost of committed work."""
    _name = 'printing.estimate'
    _description = 'Printing Estimate'
    _inherit = ['mail.thread', 'mail.activity.mixin',
                'printing.external.ref.mixin', 'printing.event.mixin',
                'printing.lifecycle.mixin']
    _order = 'id desc'

    _state_transitions = {
        'draft': ('computed', 'cancelled'),
        'computed': ('approved', 'cancelled'),
        'approved': ('superseded', 'cancelled'),
    }

    name = fields.Char(required=True, copy=False, readonly=True,
                       default=lambda self: self.env._('New'))
    spec_id = fields.Many2one(
        'printing.spec', required=True, tracking=True,
        domain=[('state', '!=', 'locked')])
    spec_title = fields.Char(related='spec_id.title', string='Job Title')
    partner_id = fields.Many2one(related='spec_id.partner_id', store=True)
    family_id = fields.Many2one(related='spec_id.family_id', store=True)
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id,
        required=True)
    state = fields.Selection([
        ('draft', 'Draft'),
        ('computed', 'Computed'),
        ('approved', 'Approved'),
        ('superseded', 'Superseded'),
        ('cancelled', 'Cancelled'),
    ], default='draft', tracking=True, copy=False)
    version = fields.Integer(default=1, readonly=True, copy=False)
    previous_estimate_id = fields.Many2one(
        'printing.estimate', readonly=True, copy=False)

    # Policies (defaults from company; snapshot per estimate)
    cost_basis = fields.Selection([
        ('estimating_rate', 'Estimating Rate'),
        ('standard_cost', 'Standard Cost'),
        ('supplier_rate', 'Supplier Rate'),
    ], required=True, default='estimating_rate',
        help="How material costs are resolved. Resource rates always come "
             "from the capability rate card. Independent from inventory "
             "valuation.")
    margin_pct = fields.Float(
        'Markup (%)',
        default=lambda self: self.env.company.printing_default_margin_pct,
        help="Added on the planned cost: price = cost × (1 + markup). The "
             "margin on the price is lower; every option shows it.")
    overhead_pct = fields.Float(
        'Overhead (%)',
        default=lambda self: self.env.company.printing_default_overhead_pct)
    count_forms = fields.Boolean(
        'Count per Press Form',
        default=lambda self: self.env.company.printing_count_forms,
        help="Charge plates, make-ready sheets and press setup for every "
             "press form of a paged job. Off: one set of plates per "
             "component and one press setup per job.")

    option_ids = fields.One2many(
        'printing.estimate.option', 'estimate_id', copy=False)
    option_count = fields.Integer(compute='_compute_option_count')
    selected_option_id = fields.Many2one(
        'printing.estimate.option', compute='_compute_selected_option')
    committed_option_id = fields.Many2one(
        'printing.estimate.option', compute='_compute_selected_option')
    skipped_routes = fields.Text(
        readonly=True, copy=False,
        help="Raw engine log of evaluated-but-unusable routes (technical; "
             "shown only under developer mode — users see the grouped "
             "presentation).")
    skipped_route_data = fields.Json(readonly=True, copy=False)
    has_skipped_routes = fields.Boolean(
        compute='_compute_skipped_routes_html')
    skipped_routes_html = fields.Html(
        compute='_compute_skipped_routes_html', sanitize=False,
        string='Excluded Routes')
    input_fingerprint = fields.Char(
        readonly=True, copy=False,
        help="Digest of the specification and policies the options were "
             "computed from (technical).")
    is_outdated = fields.Boolean(
        compute='_compute_is_outdated',
        help="The specification or the policies changed after the options "
             "were computed.")
    compute_warning = fields.Text(compute='_compute_compute_warning')
    sale_order_id = fields.Many2one('sale.order', readonly=True, copy=False)
    notes = fields.Text()

    _margin_range = models.Constraint(
        'CHECK(margin_pct >= 0 AND margin_pct < 1000)',
        'Margin percentage out of range.')
    _overhead_range = models.Constraint(
        'CHECK(overhead_pct >= 0 AND overhead_pct < 1000)',
        'Overhead percentage out of range.')

    def _state_label(self):
        self.ensure_one()
        labels = dict(self._fields['state']._description_selection(self.env))
        return labels.get(self.state, self.state)

    def _printing_event_text(self, event_name, payload):
        texts = {
            'printing.estimate.approved': self.env._("Estimate approved."),
            'printing.quote.generated': self.env._("Quotation prepared."),
            'printing.quote.committed': self.env._(
                "Quotation confirmed: the selected option is committed."),
        }
        return texts.get(event_name) or super()._printing_event_text(
            event_name, payload)

    @api.depends('option_ids')
    def _compute_option_count(self):
        for estimate in self:
            estimate.option_count = len(estimate.option_ids)

    @api.depends(
        'state', 'input_fingerprint', 'currency_id', 'cost_basis',
        'margin_pct', 'overhead_pct', 'count_forms',
        'spec_id.finished_width_mm', 'spec_id.finished_height_mm',
        'spec_id.open_width_mm', 'spec_id.open_height_mm',
        'spec_id.bleed_mm', 'spec_id.pages', 'spec_id.has_pages',
        'spec_id.component_ids.sequence', 'spec_id.component_ids.role',
        'spec_id.component_ids.material_id',
        'spec_id.component_ids.colours_front',
        'spec_id.component_ids.colours_back',
        'spec_id.finishing_ids.sequence', 'spec_id.finishing_ids.process_id',
        'spec_id.finishing_ids.apply_to', 'spec_id.quantity_ids.quantity')
    def _compute_is_outdated(self):
        for estimate in self:
            estimate.is_outdated = (
                estimate.state in ('computed', 'approved')
                and estimate._inputs_changed())

    @api.depends('is_outdated', 'state', 'option_ids.line_ids.section',
                 'option_ids.line_ids.amount',
                 'option_ids.line_ids.product_id')
    @api.depends_context('lang')
    def _compute_compute_warning(self):
        for estimate in self:
            warnings = []
            if estimate.is_outdated:
                warnings.append(estimate._outdated_message())
            free = estimate.option_ids.line_ids.filtered(
                lambda l: l.section == 'material' and not l.amount)
            if free:
                warnings.append(self.env._(
                    "No cost was found for %(materials)s: the options "
                    "contain this material for free.",
                    materials=", ".join(
                        free.product_id.mapped('display_name'))))
            estimate.compute_warning = "\n".join(warnings)

    @api.depends('skipped_route_data')
    @api.depends_context('lang')
    def _compute_skipped_routes_html(self):
        """Grouped, human presentation of engine exclusions: one card per
        (machine, reason), listing every affected quantity once."""
        from markupsafe import Markup, escape
        for estimate in self:
            entries = estimate.skipped_route_data or []
            estimate.has_skipped_routes = bool(entries)
            if not entries:
                estimate.skipped_routes_html = Markup(
                    '<div class="text-muted">%s</div>') % self.env._(
                    "Every configured route was compatible with this "
                    "specification.")
                continue
            grouped = {}
            for entry in entries:
                reason = engine_text(
                    self.env, entry.get('message'), entry['reason'])
                key = (entry['resource'], entry['process'], reason)
                grouped.setdefault(key, []).append(entry['quantity'])
            cards = []
            for (resource, process, reason), quantities in grouped.items():
                qty_text = " · ".join(
                    formatLang(self.env, quantity, digits=0)
                    for quantity in sorted(set(quantities)))
                cards.append(Markup(
                    '<div class="card mb-2"><div class="card-body py-2">'
                    '<div class="d-flex align-items-center mb-1">'
                    '<strong>%(resource)s</strong>'
                    '<span class="badge text-bg-secondary ms-2">%(process)s'
                    '</span>'
                    '<span class="badge text-bg-warning ms-auto">%(status)s'
                    '</span></div>'
                    '<div>%(reason)s</div>'
                    '<div class="text-muted small mt-1">%(qty_label)s '
                    '%(quantities)s</div>'
                    '</div></div>') % {
                        'resource': escape(resource),
                        'process': escape(process),
                        'status': self.env._('Not Compatible'),
                        'reason': escape(reason),
                        'qty_label': self.env._('Affected quantities:'),
                        'quantities': qty_text,
                    })
            estimate.skipped_routes_html = Markup('').join(cards)

    @api.depends('option_ids.is_selected', 'option_ids.is_committed')
    def _compute_selected_option(self):
        for estimate in self:
            estimate.selected_option_id = estimate.option_ids.filtered(
                'is_selected')[:1]
            estimate.committed_option_id = estimate.option_ids.filtered(
                'is_committed')[:1]

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'printing.estimate') or '/'
        return super().create(vals_list)

    def write(self, vals):
        if not set(vals) <= NON_DRAFT_WRITABLE:
            for estimate in self:
                if estimate.state in PROTECTED_STATES:
                    raise UserError(self.env._(
                        "Estimate %(name)s is %(state)s and immutable. "
                        "Create a new version instead.",
                        name=estimate.name, state=estimate._state_label()))
        return super().write(vals)

    def unlink(self):
        for estimate in self:
            if (estimate.state in PROTECTED_STATES
                    or estimate.committed_option_id):
                raise UserError(self.env._(
                    "Estimate %(name)s is %(state)s and part of the "
                    "commercial audit trail; it cannot be deleted.",
                    name=estimate.name, state=estimate._state_label()))
        return super().unlink()

    # ------------------------------------------------------------------
    # Outdated options
    # ------------------------------------------------------------------

    def _current_fingerprint(self):
        """Digest of what the specification and the policies ask for now.

        Rates, machine limits and paper sizes are left out on purpose: they
        are master data, and an approved price does not follow them.
        """
        self.ensure_one()
        spec = self.spec_id
        return fingerprint({
            'spec': spec._origin.id or 0,
            'finished': [spec.finished_width_mm, spec.finished_height_mm],
            'open': [spec.open_width_mm, spec.open_height_mm],
            'bleed': spec.bleed_mm,
            'pages': spec.pages if spec.has_pages else None,
            'components': [
                [component.role, component.material_id._origin.id,
                 component.colours_front, component.colours_back]
                for component in self._ordered(spec.component_ids)],
            'finishing': [
                [finishing.process_id._origin.id, finishing.apply_to]
                for finishing in self._ordered(spec.finishing_ids)],
            'quantities': self._distinct_quantities(),
            'currency': self.currency_id._origin.id,
            'cost_basis': self.cost_basis,
            'margin_pct': self.margin_pct,
            'overhead_pct': self.overhead_pct,
            'count_forms': self.count_forms,
        })

    def _inputs_changed(self):
        self.ensure_one()
        return fingerprint_differs(
            self.input_fingerprint, self._current_fingerprint())

    def _outdated_message(self):
        self.ensure_one()
        if self.state == 'computed':
            return self.env._(
                "The specification or the policies of %(name)s changed after "
                "its options were computed. Compute the options again.",
                name=self.name)
        return self.env._(
            "The specification of %(name)s changed after it was priced. "
            "Create a new estimate version, or undo the change on the "
            "specification.", name=self.name)

    def _check_not_outdated(self):
        for estimate in self:
            if estimate._inputs_changed():
                raise UserError(estimate._outdated_message())

    @api.model
    def _ordered(self, lines):
        # The cache keeps creation order until the lines are read again;
        # sort, so that both orders give the same operations.
        return lines.sorted(lambda l: (l.sequence, l._origin.id or 0))

    def _distinct_quantities(self):
        return sorted(set(self.spec_id.quantity_ids.mapped('quantity')))

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def action_compute(self):
        for estimate in self:
            if estimate.state in PROTECTED_STATES:
                raise UserError(self.env._(
                    "Estimate %(name)s is immutable.", name=estimate.name))
            estimate.spec_id._validate_complete()
            spec_input = estimate._build_spec_input()
            printing_resources = estimate._printing_resource_inputs(spec_input)
            support_resources = estimate._support_resource_inputs()
            config = EngineConfig(
                margin_pct=estimate.margin_pct,
                overhead_pct=estimate.overhead_pct,
                count_forms=estimate.count_forms)
            options, skipped = pipeline.compute_options(
                spec_input, printing_resources, support_resources, config)
            if not options:
                reasons = "\n".join(dict.fromkeys(
                    f"• {entry['resource']}: " + engine_text(
                        self.env, entry['message'], entry['reason'])
                    for entry in skipped)) or self.env._(
                    "No active printing machine is configured. Add one "
                    "under Configuration → Production Resources.")
                raise UserError(self.env._(
                    "Prentiq could not build a production route for "
                    "%(spec)s. Review the excluded-route reasons "
                    "below:\n%(reasons)s",
                    spec=estimate.spec_id.display_name, reasons=reasons))
            chosen = estimate._chosen_alternative()
            estimate.option_ids.unlink()
            estimate._create_options(options)
            estimate.write({
                'skipped_route_data': skipped,
                'skipped_routes': "\n".join(
                    f"{entry['resource']} @ qty "
                    f"{format_number(entry['quantity'])}: {entry['reason']}"
                    for entry in skipped),
                'input_fingerprint': estimate._current_fingerprint(),
            })
            estimate._set_state('computed')
            estimate._preselect_option(*chosen)
        return True

    def _chosen_alternative(self):
        """(quantity, press) picked before on this estimate, else on the
        version it replaces."""
        self.ensure_one()
        previous = self.previous_estimate_id
        option = (self.selected_option_id or previous.committed_option_id
                  or previous.selected_option_id)
        return option.quantity, option.printing_resource_id

    def _preselect_option(self, quantity, press):
        """Keep the alternative chosen before the (re)computation; computing
        again must not turn a 5,000 quotation into a 1,000 one. Without one:
        the cheapest option of the smallest quantity."""
        self.ensure_one()
        options = self.option_ids.sorted(
            key=lambda o: (o.quantity, o.price_total))
        same_quantity = options.filtered(lambda o: o.quantity == quantity)
        same_route = same_quantity.filtered(
            lambda o: o.printing_resource_id == press)
        (same_route or same_quantity or options)[:1].is_selected = True

    def _create_options(self, options):
        self.ensure_one()
        rounding = self.currency_id.rounding
        for result in options:
            option = self.env['printing.estimate.option'].create({
                'estimate_id': self.id,
                'quantity': result.quantity,
                'route_name': result.route_name,
                'printing_resource_id': result.printing_resource_id,
                'planned_cost': pipeline.round_money(
                    result.planned_cost, rounding),
                'unit_cost': result.unit_cost,
                'price_unit': pipeline.round_money(
                    result.price_unit, rounding),
                'margin_pct': result.margin_pct,
                'calc_trace': result.trace,
            })
            self.env['printing.estimate.line'].create([
                {
                    'option_id': option.id,
                    'sequence': index,
                    'section': line.section,
                    'name': line.description,
                    'description_data': line.messages,
                    'quantity': line.quantity,
                    'uom_label': line.uom_label,
                    'rate': line.rate,
                    'rate_source': line.rate_source,
                    'amount': pipeline.round_money(line.amount, rounding),
                    'process_id': self._process_by_code(line.process_code).id,
                    'resource_id': line.resource_id or False,
                    'product_id': line.product_id or False,
                    'duration_min': line.duration_min,
                    'workcenter_id': line.workcenter_id or False,
                }
                for index, line in enumerate(result.lines)
            ])

    @api.model
    def _process_by_code(self, code):
        if not code:
            return self.env['printing.process']
        return self.env['printing.process'].search(
            [('code', '=', code)], limit=1)

    def _build_spec_input(self):
        self.ensure_one()
        spec = self.spec_id
        return SpecInput(
            finished_width_mm=spec.finished_width_mm,
            finished_height_mm=spec.finished_height_mm,
            open_width_mm=spec.open_width_mm,
            open_height_mm=spec.open_height_mm,
            bleed_mm=spec.bleed_mm,
            pages=spec.pages,
            has_pages=spec.family_id.has_pages,
            components=tuple(
                ComponentInput(
                    role=component.role,
                    material=self._material_input(component.material_id),
                    colours_front=component.colours_front,
                    colours_back=component.colours_back,
                ) for component in self._ordered(spec.component_ids)),
            finishing=tuple(
                FinishingInput(
                    process_code=finishing.process_id.code,
                    process_name=finishing.process_id.name,
                    apply_to=finishing.apply_to,
                ) for finishing in self._ordered(spec.finishing_ids)),
            quantities=tuple(self._distinct_quantities()),
        )

    def _material_input(self, product):
        self.ensure_one()
        rate, source = self._resolve_material_rate(product)
        return MaterialInput(
            product_id=product.id,
            name=product.display_name,
            sheet_width_mm=product.sheet_width_mm,
            sheet_height_mm=product.sheet_height_mm,
            unit_cost=rate,
            cost_source=source,
            price_breaks=(self._supplier_price_breaks(product)
                          if source.startswith('supplier:') else ()),
        )

    def _resolve_material_rate(self, product):
        """Cost-basis policy: returns (rate, source_label), the rate in the
        currency of the estimate."""
        self.ensure_one()
        company = self._estimating_company()
        product = product.with_company(company)
        rate, source = product.standard_price, 'standard_cost'
        if self.cost_basis == 'estimating_rate':
            if product.printing_estimating_rate:
                rate, source = (product.printing_estimating_rate,
                                'estimating_rate')
            else:
                source = 'standard_cost(fallback)'
        elif self.cost_basis == 'supplier_rate':
            price_breaks = self._supplier_price_breaks(product)
            if price_breaks:
                return price_breaks[0][1:]
            source = 'standard_cost(fallback)'
        return self._to_estimate_currency(rate, company.currency_id), source

    def _supplier_price_breaks(self, product):
        """((from_sheets, rate, source), …) of the vendor prices valid today.

        The vendor is the one Purchase would select for each quantity: valid
        dates, company, variant, minimum quantity, discount, best price. The
        rate is per stock unit and in the currency of the estimate.
        """
        self.ensure_one()
        product = product.with_company(self._estimating_company())
        starts = {0.0} | {
            seller.product_uom_id._compute_quantity(
                seller.min_qty, product.uom_id, round=False)
            for seller in product.seller_ids}
        price_breaks = []
        for start in sorted(starts):
            seller = product._select_seller(
                quantity=start, uom_id=product.uom_id)
            if not seller:
                continue
            source = f'supplier:{seller.partner_id.name}'
            if start and not price_breaks:
                # Every price has a minimum. A smaller job still buys that
                # minimum, so its price is closer to the truth than the
                # standard cost.
                source_below = f'{source} (min {start:.10g})'
                price_breaks.append((0.0, self._to_estimate_currency(
                    seller.price_discounted, seller.currency_id),
                    source_below))
            price_breaks.append((start, self._to_estimate_currency(
                seller.price_discounted, seller.currency_id), source))
        return tuple(price_breaks)

    def _estimating_company(self):
        return self.company_id or self.env.company

    def _to_estimate_currency(self, amount, currency):
        """Rates may be kept in another currency; costs never mix them."""
        self.ensure_one()
        if not amount or not currency or currency == self.currency_id:
            return amount
        missing = self._currency_without_rate(currency | self.currency_id)
        if missing:
            raise UserError(self.env._(
                "No exchange rate is configured for %(currency)s. Add "
                "one, or enter the rate in %(target)s.",
                currency=missing.name, target=self.currency_id.name))
        return currency._convert(
            amount, self.currency_id, self._estimating_company(), round=False)

    def _currency_without_rate(self, currencies):
        """First currency that upstream would convert 1:1, because the
        company has no rate for it at all."""
        company = self._estimating_company()
        return (currencies - company.currency_id).filtered(
            lambda currency: not currency.sudo().rate_ids.filtered(
                lambda r: not r.company_id
                or r.company_id == company.root_id))[:1]

    def _resource_domain(self):
        return [('company_id', 'in',
                 [False, self._estimating_company().id])]

    def _printing_resource_inputs(self, spec_input):
        self.ensure_one()
        resources = self.env['printing.process.resource'].search([
            ('process_id.category', '=', 'printing'),
            ('resource_type', '=', 'workcenter'),
            *self._resource_domain(),
        ])
        return [self._resource_input(resource) for resource in resources]

    def _support_resource_inputs(self):
        """Candidates per non-printing process used by the spec, preferred
        first, plus every plate-basis prepress process. The engine takes the
        first one that can handle the sheets."""
        self.ensure_one()
        processes = self.spec_id.finishing_ids.process_id
        processes |= self.env['printing.process'].search(
            [('quantity_basis', '=', 'plate')])
        resources = self.env['printing.process.resource'].search([
            ('process_id', 'in', processes.ids),
            *self._resource_domain(),
        ])
        return {
            process.code: tuple(
                self._resource_input(resource)
                for resource in candidates.sorted(
                    key=lambda r: (not r.is_preferred, r.id)))
            for process, candidates in resources.grouped(
                'process_id').items()}

    def _resource_input(self, resource):
        workcenter = resource.workcenter_id

        def amount(value):
            return self._to_estimate_currency(value, resource.currency_id)
        return ResourceInput(
            id=resource.id,
            # In the estimator's language, like the names of the processes.
            name=resource.display_name,
            process_code=resource.process_id.code,
            process_name=resource.process_id.name,
            process_category=resource.process_id.category,
            quantity_basis=resource.process_id.quantity_basis,
            resource_type=resource.resource_type,
            setup_time_min=resource.setup_time_min,
            setup_cost=amount(resource.setup_cost),
            run_rate_basis=resource.run_rate_basis,
            run_rate_value=amount(resource.run_rate_value),
            run_speed_per_hour=resource.run_speed_per_hour,
            min_charge=amount(resource.min_charge),
            min_sheet_width_mm=resource.min_sheet_width_mm,
            min_sheet_height_mm=resource.min_sheet_height_mm,
            max_sheet_width_mm=resource.max_sheet_width_mm,
            max_sheet_height_mm=resource.max_sheet_height_mm,
            max_colours=resource.max_colours,
            requires_plates=resource.requires_plates,
            waste_setup_sheets=resource.waste_setup_sheets,
            waste_run_pct=resource.waste_run_pct,
            is_perfecting=workcenter.press_is_perfecting,
            workcenter_id=workcenter.id,
            vendor_id=resource.vendor_id.id,
            service_product_id=resource.service_product_id.id,
        )

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def action_approve(self):
        for estimate in self:
            if estimate.state != 'computed':
                raise UserError(self.env._(
                    "Only computed estimates can be approved."))
            if not estimate.option_ids:
                raise UserError(self.env._(
                    "An estimate without options cannot be approved."))
            estimate._check_not_outdated()
            estimate._set_state('approved')
            previous = estimate.previous_estimate_id
            if previous and previous.state == 'approved':
                previous._set_state('superseded')
            estimate._fire_printing_event('printing.estimate.approved')
        return True

    def action_cancel(self):
        for estimate in self:
            if estimate.committed_option_id:
                raise UserError(self.env._(
                    "An estimate with a committed option cannot be "
                    "cancelled."))
            estimate._set_state('cancelled')

    def action_new_version(self):
        self.ensure_one()
        new_estimate = self.copy({
            'previous_estimate_id': self.id,
            'version': self.version + 1,
            'spec_id': self.spec_id.id,
            'margin_pct': self.margin_pct,
            'overhead_pct': self.overhead_pct,
            'cost_basis': self.cost_basis,
            'count_forms': self.count_forms,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'printing.estimate',
            'res_id': new_estimate.id,
            'view_mode': 'form',
        }

    # ------------------------------------------------------------------
    # Quotation bridge
    # ------------------------------------------------------------------

    def action_view_sale_order(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': self.sale_order_id.id,
            'view_mode': 'form',
        }

    def action_generate_quotation(self):
        self.ensure_one()
        if self.state != 'approved':
            raise UserError(self.env._(
                "Approve the estimate before generating a quotation."))
        option = self.selected_option_id
        if not option:
            raise UserError(self.env._(
                "Select a commercial option first."))
        self._check_not_outdated()
        order = self.sale_order_id
        if order.state == 'sale':
            raise UserError(self.env._(
                "The linked quotation %(order)s is already confirmed. "
                "Use a new estimate version for commercial changes.",
                order=order.name))
        product = self.spec_id.get_or_create_finished_product()
        lines = self.env['sale.order.line']
        if order.state in ('draft', 'sent'):
            lines = order.order_line.filtered(
                lambda l: l.printing_estimate_id == self)
        else:
            order, lines = self._take_over_open_quotation()
        if not order:
            order = self.env['sale.order'].create({
                'partner_id': self.partner_id.id,
                'company_id': self._estimating_company().id,
                'origin': self.name,
            })
        self.sale_order_id = order
        line_vals = self._prepare_sale_line_vals(
            product, option, order.currency_id)
        line = lines[:1]
        if line:
            line.write(line_vals)
        else:
            line_vals['order_id'] = order.id
            line = self.env['sale.order.line'].create(line_vals)
        option.write({'sale_line_id': line.id})
        self._fire_printing_event('printing.quote.generated')
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'sale.order',
            'res_id': order.id,
            'view_mode': 'form',
        }

    def _take_over_open_quotation(self):
        """(order, line) of an earlier version whose quotation is still open.

        A new version replaces that offer. A second quotation next to it
        would count the same job twice and leave the old price open to
        acceptance.
        """
        self.ensure_one()
        order = self.env['sale.order']
        lines = self.env['sale.order.line']
        previous = self.previous_estimate_id
        while previous:
            order = previous.sale_order_id
            lines = order.order_line.filtered(
                lambda l: l.printing_estimate_id == previous)
            if (order.state in ('draft', 'sent') and lines
                    and order.company_id == self._estimating_company()
                    and order.partner_id.commercial_partner_id
                    == self.partner_id.commercial_partner_id):
                break
            previous = previous.previous_estimate_id
        else:
            return order.browse(), lines.browse()
        previous.option_ids.filtered('sale_line_id').write(
            {'sale_line_id': False})
        if order.state == 'sent':
            # The customer holds the former price: the new one is not sent.
            order.action_draft()
        if order.origin == previous.name:
            order.origin = self.name
        order.message_post(body=self.env._(
            "Estimate %(new)s (version %(version)s) replaces %(old)s on this "
            "quotation. Send it to the customer again.",
            new=self.name, version=self.version, old=previous.name))
        return order, lines

    def _customer_spec_summary(self, option):
        """Customer-relevant specification lines: size/pages, material,
        colours, finishing. Never machines, routes, rates or margins."""
        self.ensure_one()
        spec = self.spec_id
        lines = [spec.summary]
        body = spec.component_ids.filtered(
            lambda c: c.role == 'body')[:1]
        if body:
            lines.append(self.env._(
                "Material: %(material)s · Colours: %(front)s/%(back)s",
                material=body.material_id.name,
                front=body.colours_front, back=body.colours_back))
        finishing = spec.finishing_ids.process_id.mapped('name')
        if finishing:
            lines.append(self.env._(
                "Finishing: %(ops)s", ops=", ".join(finishing)))
        lines.append(self.env._(
            "Quantity: %(qty)s",
            qty=formatLang(self.env, option.quantity, digits=0)))
        return "\n".join(lines)

    def _prepare_sale_line_vals(self, product, option, currency=None):
        self.ensure_one()
        # The description is customer-facing stored text (quotation line,
        # portal, PDF): build it in the CUSTOMER's language, not the
        # estimator's, so each customer reads a single-language document.
        summary_self = self
        if self.partner_id.lang:
            summary_self = self.with_context(lang=self.partner_id.lang)
        # Customer-facing description: specification only — internal route
        # and machine names never leak onto commercial documents.
        return {
            'product_id': product.id,
            'name': summary_self._customer_spec_summary(option),
            'printing_estimate_id': self.id,
            **option._sale_line_amounts(currency),
        }


class PrintingEstimateOption(models.Model):
    """One commercial/production alternative (quantity × route)."""
    _name = 'printing.estimate.option'
    _description = 'Printing Estimate Option'
    _order = 'estimate_id, quantity, price_total'

    estimate_id = fields.Many2one(
        'printing.estimate', required=True, ondelete='cascade', index=True)
    currency_id = fields.Many2one(related='estimate_id.currency_id')
    company_id = fields.Many2one(related='estimate_id.company_id')
    state = fields.Selection(related='estimate_id.state', store=True)
    quantity = fields.Float(required=True)
    route_name = fields.Char(required=True)
    printing_resource_id = fields.Many2one(
        'printing.process.resource', string='Printing Route')
    line_ids = fields.One2many(
        'printing.estimate.line', 'option_id')
    planned_cost = fields.Monetary(readonly=True)
    unit_cost = fields.Float(readonly=True, digits=(16, 2))
    price_unit = fields.Monetary(readonly=True)
    price_total = fields.Monetary(compute='_compute_price_total', store=True)
    margin_pct = fields.Float(
        'Markup (%)', readonly=True, aggregator='avg',
        help="Added on the planned cost: price = cost × (1 + markup).")
    margin_amount = fields.Monetary(compute='_compute_price_total', store=True)
    margin_on_price_pct = fields.Float(
        'Margin on Price (%)', compute='_compute_price_total', store=True,
        aggregator='avg',
        help="Margin as a share of the selling price — the same figure as "
             "the planned margin of the job. A 30% markup is 23.1% here.")
    is_selected = fields.Boolean(copy=False)
    is_committed = fields.Boolean(copy=False, readonly=True)
    selection_state = fields.Selection([
        ('committed', 'Committed'),
        ('selected', 'Selected'),
        ('alternative', 'Alternative'),
    ], compute='_compute_selection_state', string='Status')

    @api.depends('is_selected', 'is_committed')
    def _compute_selection_state(self):
        for option in self:
            option.selection_state = (
                'committed' if option.is_committed
                else 'selected' if option.is_selected
                else 'alternative')
    sale_line_id = fields.Many2one('sale.order.line', readonly=True, copy=False)
    calc_trace = fields.Json(readonly=True)

    _positive_qty = models.Constraint(
        'CHECK(quantity > 0)', 'Option quantity must be positive.')

    @api.depends('quantity', 'price_unit', 'planned_cost')
    def _compute_price_total(self):
        for option in self:
            option.price_total = option.price_unit * option.quantity
            option.margin_amount = option.price_total - option.planned_cost
            option.margin_on_price_pct = (
                option.margin_amount / option.price_total * 100
                if option.price_total else 0.0)

    @api.depends('quantity', 'route_name')
    @api.depends_context('lang')
    def _compute_display_name(self):
        for option in self:
            quantity = formatLang(self.env, option.quantity, digits=0)
            option.display_name = f"{quantity} × {option.route_name}"

    def _check_estimate_open(self):
        for option in self:
            if option.estimate_id.state in PROTECTED_STATES:
                raise UserError(self.env._(
                    "Options of the %(state)s estimate %(name)s are "
                    "immutable snapshots.",
                    state=option.estimate_id._state_label(),
                    name=option.estimate_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        options = super().create(vals_list)
        options._check_estimate_open()
        return options

    def write(self, vals):
        allowed_after_commit = {'sale_line_id'}
        allowed_when_approved = {'is_selected', 'sale_line_id'}
        if 'is_committed' in vals:
            raise UserError(self.env._(
                "An option is committed by confirming its quotation."))
        for option in self:
            if option.is_committed and not (set(vals) <= allowed_after_commit):
                raise UserError(self.env._(
                    "Option %(name)s is committed to an order and can no "
                    "longer change.", name=option.display_name))
            if not (set(vals) <= allowed_when_approved):
                option._check_estimate_open()
        result = super().write(vals)
        if 'estimate_id' in vals:
            # Nor can an option be moved into a protected estimate.
            self._check_estimate_open()
        return result

    def unlink(self):
        for option in self:
            if (option.is_committed
                    or option.estimate_id.state in PROTECTED_STATES):
                raise UserError(self.env._(
                    "Option %(name)s belongs to a protected estimate and "
                    "cannot be deleted.", name=option.display_name))
        return super().unlink()

    @api.constrains('is_committed', 'estimate_id')
    def _check_single_commitment(self):
        for option in self.filtered('is_committed'):
            siblings = option.estimate_id.option_ids - option
            if siblings.filtered('is_committed'):
                raise ValidationError(self.env._(
                    "Only one option of an estimate can be committed."))

    def action_select(self):
        for option in self:
            if option.estimate_id.committed_option_id:
                raise UserError(self.env._(
                    "The estimate already has a committed option."))
            (option.estimate_id.option_ids - option).write(
                {'is_selected': False})
            option.is_selected = True
            # Keep a draft quotation line in sync with the selection.
            line = option.estimate_id.sale_order_id.order_line.filtered(
                lambda l: l.printing_estimate_id == option.estimate_id)
            if line and line.order_id.state in ('draft', 'sent'):
                line.write(option._sale_line_amounts(line.currency_id))
                option.sale_line_id = line
        return True

    def _sale_line_amounts(self, currency=None):
        """Quantity and prices of this option on a quotation line."""
        self.ensure_one()
        estimate = self.estimate_id
        currency = currency or self.currency_id
        missing = (currency != self.currency_id
                   and estimate._currency_without_rate(
                       currency | self.currency_id))
        if missing:
            raise UserError(self.env._(
                "No exchange rate is configured for %(currency)s, so the "
                "price cannot be converted from %(estimate_currency)s to %(target)s. "
                "Add a rate, or use a pricelist in %(estimate_currency)s.",
                currency=missing.name, estimate_currency=self.currency_id.name,
                target=currency.name))

        def amount(value):
            return self.currency_id._convert(
                value, currency, estimate._estimating_company(), round=False)
        product = estimate.spec_id.finished_product_id
        return {
            'product_uom_qty': self.quantity,
            # Options are priced per unit of the product.
            **({'product_uom_id': product.uom_id.id} if product else {}),
            'price_unit': amount(self.price_unit),
            # Convenience mirror only — authoritative planned cost is the
            # committed estimate option (sale_margin display).
            'purchase_price': amount(self.unit_cost),
            'printing_estimate_option_id': self.id,
        }

    def _mark_committed(self):
        """Called by the order-confirmation flow. One-way transition."""
        for option in self:
            if not option.is_committed:
                super(PrintingEstimateOption, option).write(
                    {'is_committed': True})
        return True


class PrintingEstimateLine(models.Model):
    """Human-readable cost buildup of one option (immutable snapshot)."""
    _name = 'printing.estimate.line'
    _description = 'Printing Estimate Cost Line'
    _order = 'option_id, sequence, id'

    option_id = fields.Many2one(
        'printing.estimate.option', required=True, ondelete='cascade',
        index=True)
    currency_id = fields.Many2one(related='option_id.currency_id')
    sequence = fields.Integer(default=10)
    section = fields.Selection([
        ('material', 'Material'),
        ('prepress', 'Prepress / Plates'),
        ('printing', 'Printing'),
        ('finishing', 'Finishing'),
        ('outsource', 'Outsource'),
        ('packing', 'Packing'),
        ('delivery', 'Delivery'),
        ('overhead', 'Overhead'),
    ], required=True)
    name = fields.Char(
        required=True, help="Description as stored by the engine (English).")
    description_data = fields.Json(readonly=True, copy=False)
    description = fields.Char(
        compute='_compute_display_texts',
        help="Description in the reader's language, with everything the "
             "amount contains beyond quantity × rate.")
    uom_display = fields.Char('Unit', compute='_compute_display_texts')
    rate_source_display = fields.Char(
        'Source of the Rate', compute='_compute_display_texts')
    quantity = fields.Float()
    uom_label = fields.Char()
    rate = fields.Float(digits=(16, 2))
    rate_source = fields.Char(
        help="Where the rate came from — snapshot for reproducibility.")
    amount = fields.Monetary()
    process_id = fields.Many2one('printing.process')
    resource_id = fields.Many2one('printing.process.resource')
    product_id = fields.Many2one('product.product')
    workcenter_id = fields.Many2one('mrp.workcenter')
    duration_min = fields.Float(
        help="Expected work-center minutes (drives generated operations).")

    @api.depends('name', 'description_data', 'uom_label', 'rate_source')
    @api.depends_context('lang')
    def _compute_display_texts(self):
        for line in self:
            line.description = "; ".join(
                text for text in (engine_text(self.env, part)
                                  for part in line.description_data or [])
                if text) or line.name
            line.uom_display = engine_text(
                self.env, message(f'uom_{line.uom_label}'),
                line.uom_label or '')
            line.rate_source_display = rate_source_text(
                self.env, line.rate_source)

    def _check_line_mutable(self):
        for line in self:
            if line.option_id.estimate_id.state in PROTECTED_STATES:
                raise UserError(self.env._(
                    "Cost lines of the %(state)s estimate %(name)s are "
                    "immutable snapshots.",
                    state=line.option_id.estimate_id._state_label(),
                    name=line.option_id.estimate_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_line_mutable()
        return lines

    def write(self, vals):
        self._check_line_mutable()
        result = super().write(vals)
        if 'option_id' in vals:
            self._check_line_mutable()
        return result

    def unlink(self):
        self._check_line_mutable()
        return super().unlink()
