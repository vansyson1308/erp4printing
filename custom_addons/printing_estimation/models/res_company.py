# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    printing_default_margin_pct = fields.Float(
        'Default Printing Markup (%)', default=30.0,
        help="DEMO/REFERENCE default — markup added on the planned cost of "
             "new estimates (price = cost × (1 + markup)), adjustable per "
             "estimate. 30% markup is a 23.1% margin on the price.")
    printing_default_overhead_pct = fields.Float(
        'Default Printing Overhead (%)', default=8.0,
        help="DEMO/REFERENCE default — managerial overhead allocation "
             "applied by the estimation engine and the job cost summary.")
    printing_count_forms = fields.Boolean(
        'Count Plates and Make-ready per Press Form', default=True,
        help="Paged work is printed as several press forms, each with its "
             "own plates, make-ready sheets and press setup; cover and body "
             "are different forms too. Off: one set of plates per component "
             "and one press setup per job, as before version 0.2. Applied "
             "to new estimates, adjustable per estimate.")
