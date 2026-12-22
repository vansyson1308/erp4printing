# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo.modules.module import load_script
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestMigration(PrintingProductionCommon):

    def test_running_parts_get_their_share_of_the_minutes(self):
        script = load_script(
            'printing_production/migrations/0.2.0/post-migrate.py',
            'printing_production_post_migrate_0_2_0')
        _spec, _estimate, _order, job = self._confirmed_job()
        workorders = job.workorder_ids.sorted('id')
        whole = workorders.mapped('duration_expected')
        self.assertTrue(all(whole))
        backorder = self._split_job(job, 2000)
        finished = workorders.mapped('duration_expected')
        parts = backorder.workorder_ids.sorted('id')
        # As version 0.1 left them; one was corrected by the planner.
        for part, minutes in zip(parts, whole):
            part.duration_expected = minutes
        parts[2].duration_expected = 7.0
        script.migrate(self.env.cr, '19.0.0.1.1')
        self.assertAlmostEqual(
            parts[0].duration_expected, whole[0] * 0.6, delta=0.02)
        self.assertAlmostEqual(
            parts[1].duration_expected, whole[1] * 0.6, delta=0.02)
        self.assertEqual(parts[2].duration_expected, 7.0)
        self.assertEqual(
            workorders.mapped('duration_expected'), finished)
