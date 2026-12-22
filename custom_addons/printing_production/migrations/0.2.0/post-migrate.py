# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Expected minutes of the running parts of split jobs.

Until 0.2.0 each part of a split job was planned, and without logged time also
costed, at the machine time of the whole job. Finished work orders are history
and keep their figures.
"""
from odoo import SUPERUSER_ID, api
from odoo.addons.mrp.models.mrp_workorder import MrpWorkorder
from odoo.tools import float_compare


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    workorders = env['mrp.workorder'].search([
        ('state', 'not in', ('done', 'cancel')),
        ('production_id.state', 'not in', ('done', 'cancel')),
        ('production_id.is_printing_job', '=', True),
        ('operation_id', '!=', False),
    ])
    for workorder in workorders:
        # What the old version stored; a value a planner entered stays.
        stored = MrpWorkorder._get_duration_expected(workorder)
        expected = workorder._get_duration_expected()
        if (float_compare(stored, expected, precision_digits=2)
                and not float_compare(workorder.duration_expected, stored,
                                      precision_digits=2)):
            workorder.duration_expected = expected
