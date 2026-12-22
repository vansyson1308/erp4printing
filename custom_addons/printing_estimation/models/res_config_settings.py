# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    printing_default_margin_pct = fields.Float(
        related='company_id.printing_default_margin_pct', readonly=False)
    printing_default_overhead_pct = fields.Float(
        related='company_id.printing_default_overhead_pct', readonly=False)
    printing_count_forms = fields.Boolean(
        related='company_id.printing_count_forms', readonly=False)
