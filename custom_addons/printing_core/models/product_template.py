# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    """Printing metadata on standard products — inventory stays native."""
    _inherit = 'product.template'

    is_printing_material = fields.Boolean('Printing Material')
    material_type = fields.Selection([
        ('paper', 'Paper'),
        ('board', 'Board'),
        ('ink', 'Ink'),
        ('plate', 'Plate'),
        ('film', 'Laminating Film'),
        ('glue', 'Glue'),
        ('packaging', 'Packaging'),
        ('other', 'Other'),
    ])
    gsm = fields.Float('Grammage (gsm)')
    sheet_width_mm = fields.Float('Sheet Width (mm)')
    sheet_height_mm = fields.Float('Sheet Height (mm)')
    coating = fields.Selection([
        ('none', 'Uncoated'),
        ('gloss', 'Gloss Coated'),
        ('matte', 'Matte Coated'),
    ])
    printing_estimating_rate = fields.Float(
        'Estimating Rate',
        help="Optional estimating cost per stock unit used by the "
             "'Estimating Rate' cost basis. Falls back to the product cost "
             "when zero. Independent from inventory valuation.")

    @api.constrains('is_printing_material', 'material_type',
                    'gsm', 'sheet_width_mm', 'sheet_height_mm')
    def _check_printing_material(self):
        for template in self:
            if not template.is_printing_material:
                continue
            if not template.material_type:
                raise ValidationError(self.env._(
                    "Printing materials need a material type."))
            if (template.gsm < 0 or template.sheet_width_mm < 0
                    or template.sheet_height_mm < 0):
                raise ValidationError(self.env._(
                    "Material dimensions and grammage cannot be negative."))
            if (template.material_type in ('paper', 'board')
                    and not (template.sheet_width_mm and template.sheet_height_mm)):
                raise ValidationError(self.env._(
                    "Sheet materials need a sheet width and height "
                    "(one product per parent sheet size)."))
