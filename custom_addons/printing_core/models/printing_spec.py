# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import formatLang

# Fields that stay writable on a locked specification (audit/communication).
LOCKED_SPEC_WRITABLE = {
    'message_follower_ids', 'message_ids', 'activity_ids', 'website_message_ids',
    'external_system', 'external_reference', 'sync_state', 'last_sync_at',
}


class PrintingSpec(models.Model):
    """First-class, versionable printing specification.

    Lifecycle: draft -> complete -> locked. Locked revisions are the
    production-committed truth and are write-protected; changes require a
    new revision (`action_revise`).
    """
    _name = 'printing.spec'
    _description = 'Printing Specification'
    _inherit = ['mail.thread', 'mail.activity.mixin',
                'printing.external.ref.mixin', 'printing.event.mixin',
                'printing.lifecycle.mixin']
    _order = 'id desc'
    # People remember the job and the customer, not the code.
    _rec_names_search = ['name', 'title', 'partner_id.name']

    _state_transitions = {
        'draft': ('complete', 'locked'),
        'complete': ('draft', 'locked'),
    }

    name = fields.Char(
        required=True, copy=False, readonly=True, default=lambda self: self.env._('New'))
    partner_id = fields.Many2one(
        'res.partner', string='Customer', required=True, tracking=True)
    family_id = fields.Many2one(
        'printing.product.family', required=True, tracking=True)
    title = fields.Char(
        required=True, tracking=True,
        help="Commercial title of the printed product, e.g. "
             "'Spring Catalogue 2026'.")
    state = fields.Selection([
        ('draft', 'Draft'),
        ('complete', 'Complete'),
        ('locked', 'Locked'),
    ], default='draft', tracking=True, copy=False)
    revision = fields.Integer(default=1, readonly=True, copy=False)
    parent_spec_id = fields.Many2one(
        'printing.spec', readonly=True, copy=False,
        help="Previous revision this specification was derived from.")
    company_id = fields.Many2one(
        'res.company', default=lambda self: self.env.company)

    # --- geometry (typed) ---
    finished_width_mm = fields.Float(tracking=True)
    finished_height_mm = fields.Float(tracking=True)
    open_width_mm = fields.Float(
        help="Open/flat width where relevant (folded products, covers).")
    open_height_mm = fields.Float()
    pages = fields.Integer(
        help="Total pages for paged products (body pages, excluding cover).")
    has_pages = fields.Boolean(related='family_id.has_pages')
    bleed_mm = fields.Float(compute='_compute_bleed_mm', store=True,
                            readonly=False)

    component_ids = fields.One2many(
        'printing.spec.component', 'spec_id', copy=True)
    finishing_ids = fields.One2many(
        'printing.spec.finishing', 'spec_id', copy=True)
    quantity_ids = fields.One2many(
        'printing.spec.quantity', 'spec_id', copy=True)
    notes = fields.Text()
    summary = fields.Char(compute='_compute_summary')
    finished_product_id = fields.Many2one(
        'product.product', readonly=True, copy=False,
        help="Finished product used on quotations and production for this "
             "specification revision (see finished-product identity service).")

    _positive_pages = models.Constraint(
        'CHECK(pages >= 0)', 'Page count cannot be negative.')

    @api.depends('family_id')
    def _compute_bleed_mm(self):
        for spec in self:
            if spec.family_id and not spec.bleed_mm:
                spec.bleed_mm = spec.family_id.default_bleed_mm

    @api.depends('title', 'finished_width_mm', 'finished_height_mm', 'pages',
                 'family_id.name', 'family_id.has_pages')
    @api.depends_context('lang')
    def _compute_summary(self):
        def side(value):
            # No thousands separator: "1.020" reads as a decimal to half of
            # the world.
            return formatLang(self.env, value, grouping=False,
                              digits=0 if value == int(value) else 1)
        for spec in self:
            parts = [spec.family_id.name or '', spec.title or '']
            if spec.finished_width_mm and spec.finished_height_mm:
                parts.append(
                    f"{side(spec.finished_width_mm)}"
                    f"×{side(spec.finished_height_mm)}mm")
            # A page count left over from another family is not priced, so
            # it must not be promised to the customer either.
            if spec.has_pages and spec.pages:
                parts.append(self.env._("%s pages", spec.pages))
            spec.summary = " · ".join(p for p in parts if p)

    @api.depends('name', 'title')
    def _compute_display_name(self):
        for spec in self:
            spec.display_name = " — ".join(
                part for part in (spec.name, spec.title) if part)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', self.env._('New')) == self.env._('New'):
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'printing.spec') or '/'
        return super().create(vals_list)

    def write(self, vals):
        if (set(vals) == {'finished_product_id'}
                and self.env.context.get('printing_identity_service')):
            return super().write(vals)
        if not set(vals) <= LOCKED_SPEC_WRITABLE:
            for spec in self:
                if spec.state == 'locked':
                    raise UserError(self.env._(
                        "Specification %(name)s is locked by a committed job. "
                        "Create a new revision instead.", name=spec.name))
        return super().write(vals)

    @api.onchange('family_id')
    def _onchange_family_id(self):
        family = self.family_id
        if not family:
            return
        if not self.component_ids:
            commands = []
            if family.has_cover:
                commands.append((0, 0, {
                    'role': 'cover',
                    'material_id': family.default_cover_material_id.id,
                    'colours_front': family.default_colours_front,
                    'colours_back': family.default_colours_back,
                }))
            commands.append((0, 0, {
                'role': 'body',
                'material_id': family.default_body_material_id.id,
                'colours_front': family.default_colours_front,
                'colours_back': family.default_colours_back,
            }))
            self.component_ids = commands
        if not self.finishing_ids:
            self.finishing_ids = [
                (0, 0, {'process_id': process.id, 'sequence': process.sequence})
                for process in family.default_finishing_process_ids]
        if not self.quantity_ids:
            self.quantity_ids = [
                (0, 0, {'quantity': qty})
                for qty in family.get_default_quantity_list()]

    @api.onchange('pages')
    def _onchange_pages(self):
        if self.has_pages and self.pages % 2 == 0 and self.pages % 4:
            # Not an error: wire-bound or perfect-bound work can take it.
            return {'warning': {
                'title': self.env._("Check the page count"),
                'message': self.env._(
                    "%(pages)s pages is not a multiple of 4: this body "
                    "cannot be folded and saddle-stitched. Stitched work "
                    "would need %(upper)s pages.",
                    pages=self.pages, upper=self.pages + 2),
            }}

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def action_mark_complete(self):
        for spec in self:
            spec._validate_complete()
            spec._set_state('complete')
            spec._fire_printing_event('printing.spec.completed')

    def _printing_event_text(self, event_name, payload):
        if event_name == 'printing.spec.completed':
            return self.env._("Specification marked complete.")
        return super()._printing_event_text(event_name, payload)

    def action_reset_draft(self):
        for spec in self:
            if spec.state == 'locked':
                raise UserError(self.env._(
                    "A locked specification cannot go back to draft."))
            spec._set_state('draft')

    def action_lock(self):
        """Freeze the revision that an accepted order is produced from.

        Impossible values are not checked here: that belongs to completing
        and pricing the specification. This one is priced and sold, perhaps
        before the check existed, and refusing would only hit the customer
        who is accepting the quotation.
        """
        for spec in self:
            if spec.state != 'complete':
                spec._raise_incomplete(spec._missing_values())
            spec._set_state('locked')

    def action_revise(self):
        self.ensure_one()
        new_spec = self.copy({
            'parent_spec_id': self.id,
            'revision': self.revision + 1,
            'state': 'draft',
            'title': self.title,
            'partner_id': self.partner_id.id,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'printing.spec',
            'res_id': new_spec.id,
            'view_mode': 'form',
        }

    def copy_data(self, default=None):
        default = dict(default or {})
        default.setdefault('state', 'draft')
        return super().copy_data(default)

    def _validate_complete(self):
        self.ensure_one()
        problems = self._missing_values()
        # A locked revision can no longer be corrected; an amendment of its
        # estimate must stay possible.
        if self.state != 'locked':
            problems += self._impossible_values()
        self._raise_incomplete(problems)

    def _raise_incomplete(self, problems):
        self.ensure_one()
        if problems:
            raise UserError(self.env._(
                "Specification %(name)s is not complete: %(problems)s.",
                name=self.name, problems="; ".join(problems)))

    def _missing_values(self):
        """What has to be filled in before the job can be priced."""
        self.ensure_one()
        problems = []
        if self.finished_width_mm <= 0 or self.finished_height_mm <= 0:
            problems.append(self.env._("finished size is missing"))
        if not self.component_ids:
            problems.append(self.env._("at least one component is required"))
        if self.family_id.has_pages and self.pages <= 0:
            problems.append(self.env._("page count is required for this family"))
        if self.family_id.has_cover and not self.component_ids.filtered(
                lambda c: c.role == 'cover'):
            problems.append(self.env._("this family requires a cover component"))
        if not self.quantity_ids:
            problems.append(self.env._("at least one quantity option is required"))
        if any(not component.material_id for component in self.component_ids):
            problems.append(self.env._("every component needs a material"))
        return problems

    def _impossible_values(self):
        """Values no press can produce, or that would be priced wrongly."""
        self.ensure_one()
        problems = []
        roles = set(self.component_ids.mapped('role'))
        if self.has_pages:
            if self.pages % 2:
                problems.append(self.env._(
                    "%(pages)s pages is impossible: a leaf has two pages",
                    pages=self.pages))
            if self.component_ids and 'body' not in roles:
                problems.append(self.env._(
                    "a paged product needs a body component, otherwise its "
                    "pages are not priced"))
        if ('cover' in roles and not self.family_id.has_cover
                and not self.has_pages):
            # It would be priced as a spread around a flat piece.
            problems.append(self.env._(
                "this family has no separate cover: use a body or insert "
                "component, or change the family"))
        if 'cover' not in roles and 'cover_only' in self.finishing_ids.mapped(
                'apply_to'):
            problems.append(self.env._(
                "a finishing operation applies to the cover only, but there "
                "is no cover component"))
        if self.bleed_mm < 0:
            problems.append(self.env._("bleed cannot be negative"))
        # Orientation-free comparison: 420×297 opens an A4, so does 297×420.
        opened = sorted((self.open_width_mm or self.finished_width_mm,
                         self.open_height_mm or self.finished_height_mm))
        finished = sorted((self.finished_width_mm, self.finished_height_mm))
        if opened[0] < finished[0] or opened[1] < finished[1]:
            problems.append(self.env._(
                "the open size is smaller than the finished size"))
        quantities = self.quantity_ids.mapped('quantity')
        if len(quantities) != len(set(quantities)):
            problems.append(self.env._("a quantity is entered twice"))
        return problems

    # ------------------------------------------------------------------
    # Finished-product identity service (documented extension point)
    # ------------------------------------------------------------------

    def get_or_create_finished_product(self):
        """Return the finished product for this specification revision.

        REFERENCE IMPLEMENTATION: one made-to-order product per specification
        revision. Companies with catalog products or repeat-job conventions
        override this single method (see docs/ADAPTATION_GUIDE.md) — the rest
        of the commercial/production chain only relies on the returned
        product being a storable consumable.
        """
        self.ensure_one()
        if not self.finished_product_id:
            # System-generated commercial artifact: sudo keeps the acting
            # user but lets estimators create the finished product without
            # full product-administration rights.
            product = self.env['product.product'].sudo().create({
                'name': f"[{self.name}] {self.title}",
                'type': 'consu',
                'is_storable': True,
                'sale_ok': True,
                'purchase_ok': False,
                'description_sale': self.summary,
            })
            # finished_product_id is intentionally writable on locked specs
            # via this controlled path only.
            self._write_finished_product(product)
        return self.finished_product_id

    def _write_finished_product(self, product):
        # Controlled identity-service path: the field is whitelisted for
        # locked specs via the context flag checked in write().
        self.with_context(
            printing_identity_service=True).write(
            {'finished_product_id': product.id})


class PrintingSpecLineGuard(models.AbstractModel):
    """Shared guard: lines of a locked specification are immutable."""
    _name = 'printing.spec.line.guard'
    _description = 'Printing Spec Line Guard'

    def _check_spec_mutable(self):
        for record in self:
            if record.spec_id.state == 'locked':
                raise ValidationError(self.env._(
                    "Specification %(name)s is locked by a committed job; "
                    "its lines cannot change. Create a new revision "
                    "instead.", name=record.spec_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_spec_mutable()
        return records

    def write(self, vals):
        self._check_spec_mutable()
        result = super().write(vals)
        if 'spec_id' in vals:
            # Nor can a line be moved into a locked specification.
            self._check_spec_mutable()
        return result

    def unlink(self):
        self._check_spec_mutable()
        return super().unlink()


class PrintingSpecComponent(models.Model):
    _name = 'printing.spec.component'
    _inherit = ['printing.spec.line.guard']
    _description = 'Printing Specification Component'
    _order = 'spec_id, sequence, id'

    spec_id = fields.Many2one(
        'printing.spec', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    role = fields.Selection([
        ('body', 'Body / Text'),
        ('cover', 'Cover'),
        ('insert', 'Insert'),
    ], required=True, default='body')
    material_id = fields.Many2one(
        'product.product', required=True,
        domain=[('is_printing_material', '=', True),
                ('material_type', 'in', ('paper', 'board'))])
    colours_front = fields.Integer(default=4)
    colours_back = fields.Integer(default=0)
    notes = fields.Char()

    _colours_positive = models.Constraint(
        'CHECK(colours_front >= 0 AND colours_back >= 0)',
        'Colour counts cannot be negative.')



class PrintingSpecFinishing(models.Model):
    _name = 'printing.spec.finishing'
    _inherit = ['printing.spec.line.guard']
    _description = 'Printing Specification Finishing Operation'
    _order = 'spec_id, sequence, id'

    spec_id = fields.Many2one(
        'printing.spec', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    process_id = fields.Many2one(
        'printing.process', required=True,
        domain=[('category', 'in', ('finishing', 'packing'))])
    apply_to = fields.Selection([
        ('all', 'Whole Job'),
        ('cover_only', 'Cover Only'),
        ('body_only', 'Body Only'),
    ], required=True, default='all',
        help="Which components this operation applies to (typed — the "
             "engine never keys on process names).")
    notes = fields.Char()



class PrintingSpecQuantity(models.Model):
    _name = 'printing.spec.quantity'
    _inherit = ['printing.spec.line.guard']
    _description = 'Printing Specification Quantity Option'
    _order = 'spec_id, quantity'

    spec_id = fields.Many2one(
        'printing.spec', required=True, ondelete='cascade', index=True)
    quantity = fields.Float(required=True)

    _quantity_positive = models.Constraint(
        'CHECK(quantity > 0)', 'Quantity options must be positive.')

