# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields, models


class MrpWorkcenter(models.Model):
    """Physical machine constraints. Costing rates live on the process
    capability mapping (printing.process.resource), not on the machine."""
    _inherit = 'mrp.workcenter'

    is_printing_press = fields.Boolean()
    press_max_sheet_width_mm = fields.Float('Max Sheet Width (mm)')
    press_max_sheet_height_mm = fields.Float('Max Sheet Height (mm)')
    press_min_sheet_width_mm = fields.Float('Min Sheet Width (mm)')
    press_min_sheet_height_mm = fields.Float('Min Sheet Height (mm)')
    press_colour_units = fields.Integer('Colour Units')
    press_is_perfecting = fields.Boolean(
        'Perfecting Press',
        help="Prints both sides in one pass. Non-perfecting presses need a "
             "second pass for duplex work.")
