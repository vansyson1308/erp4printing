# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PrintingProcess(models.Model):
    """WHAT must happen — semantic operation, independent of machine/vendor."""
    _name = 'printing.process'
    _description = 'Printing Process'
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    category = fields.Selection([
        ('prepress', 'Prepress'),
        ('printing', 'Printing'),
        ('finishing', 'Finishing'),
        ('packing', 'Packing'),
    ], required=True, default='finishing')
    quantity_basis = fields.Selection([
        ('press_sheet', 'Per Press Sheet'),
        ('finished_unit', 'Per Finished Unit'),
        ('impression', 'Per Impression'),
        ('plate', 'Per Plate'),
        ('fixed', 'Fixed / Per Setup'),
    ], required=True, default='press_sheet',
        help="How the estimation engine quantifies the work of this process.")
    sequence = fields.Integer(default=10,
                              help="Default operation order in production.")
    description = fields.Text(translate=True)
    active = fields.Boolean(default=True)
    resource_ids = fields.One2many(
        'printing.process.resource', 'process_id', string='Resources')
    resource_count = fields.Integer(compute='_compute_resource_count')

    _code_uniq = models.Constraint(
        'UNIQUE(code)', 'Process code must be unique.')

    @api.depends('resource_ids')
    def _compute_resource_count(self):
        for process in self:
            process.resource_count = len(process.resource_ids)


class PrintingProcessResource(models.Model):
    """HOW/WHERE a process can execute — one candidate per row.

    Carries the typed capability constraints and the DEMO/REFERENCE rate card
    used by the estimation engine. Rates here are estimating rates and are
    deliberately independent from accounting valuation.
    """
    _name = 'printing.process.resource'
    _description = 'Printing Process Resource / Capability'
    _order = 'process_id, is_preferred desc, id'

    name = fields.Char(compute='_compute_name', store=True)
    process_id = fields.Many2one(
        'printing.process', required=True, ondelete='cascade', index=True)
    process_category = fields.Selection(related='process_id.category')
    resource_type = fields.Selection([
        ('workcenter', 'Internal Work Center'),
        ('vendor', 'External Vendor'),
    ], required=True, default='workcenter')
    workcenter_id = fields.Many2one('mrp.workcenter', index=True)
    vendor_id = fields.Many2one(
        'res.partner', domain=[('is_company', '=', True)])
    service_product_id = fields.Many2one(
        'product.product', domain=[('type', '=', 'service')],
        help="Service product used on purchase orders for outsourced work.")
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)
    currency_id = fields.Many2one(
        'res.currency', default=lambda self: self.env.company.currency_id,
        required=True)

    # --- rates (typed; calculation-critical) ---
    setup_time_min = fields.Float(
        'Setup Time (min)', default=0.0)
    setup_cost = fields.Monetary(default=0.0)
    run_rate_basis = fields.Selection([
        ('per_hour', 'Per Hour'),
        ('per_1000_impressions', 'Per 1000 Impressions'),
        ('per_click', 'Per Click'),
        ('per_sheet', 'Per Sheet'),
        ('per_unit', 'Per Unit'),
    ], required=True, default='per_unit')
    run_rate_value = fields.Monetary(default=0.0)
    run_speed_per_hour = fields.Float(
        help="Work units (in the process quantity basis) processed per hour. "
             "Used for expected work-order durations and per-hour costing.")
    min_charge = fields.Monetary(default=0.0)

    # --- capability constraints (typed) ---
    # Limits are orientation-free: a sheet that fits turned by 90° fits.
    min_sheet_width_mm = fields.Float(default=0.0)
    min_sheet_height_mm = fields.Float(default=0.0)
    max_sheet_width_mm = fields.Float(default=0.0)
    max_sheet_height_mm = fields.Float(default=0.0)
    max_colours = fields.Integer(
        default=0, help="0 = unconstrained.")
    requires_plates = fields.Boolean(
        help="Offset-like printing resource: plates are required per colour "
             "and side. Digital-like resources leave this unchecked.")

    # --- waste assumptions (typed; DEMO/REFERENCE values in demo data) ---
    waste_setup_sheets = fields.Float(
        default=0.0,
        help="Make-ready waste in press sheets per setup. On a press with "
             "plates, one setup is one press form, both sides.")
    waste_run_pct = fields.Float(
        default=0.0, help="Running waste as % of net press sheets (0-100).")

    is_preferred = fields.Boolean(
        help="Preferred among the resources of the same process.")
    active = fields.Boolean(default=True)

    @api.depends('process_id.name', 'resource_type',
                 'workcenter_id.name', 'vendor_id.name')
    def _compute_name(self):
        for resource in self:
            resource.name = resource._get_label()

    @api.depends('name', 'process_id.name')
    @api.depends_context('lang')
    def _compute_display_name(self):
        # ``name`` is stored in the language of whoever saved it last; the
        # process has a name in every language.
        for resource in self:
            # sudo: whoever may read ``name`` may read the same words here,
            # also without rights on work centers.
            resource.display_name = resource.sudo()._get_label()

    def _get_label(self):
        self.ensure_one()
        executor = (self.workcenter_id if self.resource_type == 'workcenter'
                    else self.vendor_id)
        return f"{self.process_id.name} @ {executor.name or '?'}"

    @api.constrains('resource_type', 'workcenter_id', 'vendor_id')
    def _check_resource_target(self):
        for resource in self:
            if resource.resource_type == 'workcenter' and not resource.workcenter_id:
                raise ValidationError(self.env._(
                    "An internal capability must reference a work center."))
            if resource.resource_type == 'vendor' and not resource.vendor_id:
                raise ValidationError(self.env._(
                    "An external capability must reference a vendor."))

    @api.constrains('run_rate_value', 'setup_cost', 'min_charge',
                    'waste_run_pct', 'run_speed_per_hour', 'run_rate_basis')
    def _check_rates(self):
        for resource in self:
            if (resource.run_rate_value < 0 or resource.setup_cost < 0
                    or resource.min_charge < 0 or resource.run_speed_per_hour < 0):
                raise ValidationError(self.env._(
                    "Rates, charges and speeds cannot be negative."))
            if (resource.run_rate_basis == 'per_hour'
                    and resource.run_rate_value
                    and not resource.run_speed_per_hour
                    and resource.process_id.quantity_basis != 'fixed'):
                # Without a speed the engine knows no running hours and
                # would charge the setup only.
                raise ValidationError(self.env._(
                    "A rate per hour needs a run speed per hour."))
            if not 0 <= resource.waste_run_pct <= 100:
                raise ValidationError(self.env._(
                    "Running waste must be between 0 and 100 percent."))

    @api.constrains('min_sheet_width_mm', 'max_sheet_width_mm',
                    'min_sheet_height_mm', 'max_sheet_height_mm')
    def _check_dimensions(self):
        for resource in self:
            if (resource.min_sheet_width_mm < 0 or resource.min_sheet_height_mm < 0
                    or resource.max_sheet_width_mm < 0
                    or resource.max_sheet_height_mm < 0):
                raise ValidationError(self.env._(
                    "Sheet dimension constraints cannot be negative."))
            if (resource.max_sheet_width_mm
                    and resource.min_sheet_width_mm > resource.max_sheet_width_mm):
                raise ValidationError(self.env._(
                    "Minimum sheet width exceeds maximum sheet width."))
            if (resource.max_sheet_height_mm
                    and resource.min_sheet_height_mm > resource.max_sheet_height_mm):
                raise ValidationError(self.env._(
                    "Minimum sheet height exceeds maximum sheet height."))
