# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PrintingProductFamily(models.Model):
    """Configurable specification template — company policy, not product code.

    A family ("Catalogue", "Flyer", "Business Card"…) controls which
    specification concepts apply and provides ergonomic defaults. Estimator
    behavior must never key on family names — only on the typed flags here.
    """
    _name = 'printing.product.family'
    _description = 'Printing Product Family'
    _order = 'sequence, name'

    name = fields.Char(required=True, translate=True)
    code = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)

    # Specification shape (typed flags, never name-based logic)
    has_pages = fields.Boolean(
        help="Paged product (catalogue, book): the specification carries a "
             "page count and body imposition uses pages per press sheet.")
    has_cover = fields.Boolean(
        help="Separate cover component with its own material and colours.")
    default_colours_front = fields.Integer(default=4)
    default_colours_back = fields.Integer(default=4)
    default_bleed_mm = fields.Float(
        default=3.0, help="Bleed allowance per edge used by imposition.")

    default_body_material_id = fields.Many2one(
        'product.product', domain=[('is_printing_material', '=', True)])
    default_cover_material_id = fields.Many2one(
        'product.product', domain=[('is_printing_material', '=', True)])
    default_finishing_process_ids = fields.Many2many(
        'printing.process', string='Default Finishing',
        domain=[('category', 'in', ('finishing', 'packing'))])
    default_quantities = fields.Char(
        default='1000,2000,5000',
        help="Comma-separated default quantity options offered to the "
             "estimator (UI convenience only).")

    require_artwork_gate = fields.Boolean(
        default=True,
        help="Production jobs of this family cannot start before the artwork "
             "approval gate is satisfied.")
    notes = fields.Text(translate=True)

    _code_uniq = models.Constraint(
        'UNIQUE(code)', 'Family code must be unique.')

    @api.constrains('default_quantities')
    def _check_default_quantities(self):
        for family in self:
            for chunk in (family.default_quantities or '').split(','):
                chunk = chunk.strip()
                if chunk and not chunk.isdigit():
                    raise ValidationError(self.env._(
                        "Default quantities must be a comma-separated list "
                        "of whole numbers, e.g. 1000,2000,5000."))

    def get_default_quantity_list(self):
        self.ensure_one()
        return [int(chunk) for chunk in (self.default_quantities or '').split(',')
                if chunk.strip().isdigit()]
