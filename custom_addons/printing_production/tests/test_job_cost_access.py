# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo.exceptions import AccessError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobCostAccess(PrintingProductionCommon):

    def test_operator_uses_job_but_not_its_margin(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job = job.with_user(self._operator())
        self.assertTrue(job.read(['job_code', 'job_quantity_display'])[0])
        for field in ('planned_total_cost', 'actual_total_cost',
                      'planned_margin', 'actual_revenue',
                      'job_cost_table_html'):
            with self.assertRaises(AccessError):
                job.read([field])
        with self.assertRaises(AccessError):
            job.get_job_cost_rows()

    def test_estimator_reads_summary_without_other_roles(self):
        _spec, estimate, _order, job = self._confirmed_job()
        estimator = self._user(
            'cost_estimator', 'printing_core.group_printing_estimator')
        job = job.with_user(estimator)
        self.assertEqual(len(job.get_job_cost_rows()), 6)
        self.assertAlmostEqual(
            job.read(['planned_total_cost'])[0]['planned_total_cost'],
            estimate.committed_option_id.planned_cost, places=2)
        self.assertTrue(job.job_cost_table_html)
