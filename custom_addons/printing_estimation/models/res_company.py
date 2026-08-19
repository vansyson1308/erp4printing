# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    printing_default_margin_pct = fields.Float(
        'Default Printing Margin (%)', default=30.0,
        help="DEMO/REFERENCE default — company margin policy, applied to new "
             "estimates and adjustable per estimate.")
    printing_default_overhead_pct = fields.Float(
        'Default Printing Overhead (%)', default=8.0,
        help="DEMO/REFERENCE default — managerial overhead allocation "
             "applied by the estimation engine and the job cost summary.")
