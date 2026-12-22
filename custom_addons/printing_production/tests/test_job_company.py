# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestJobCompany(PrintingProductionCommon):
    """The shop lives in a second company; the user confirming the order
    has the first one active."""

    @classmethod
    def _get_fixture_env(cls):
        env = cls.env
        cls.main_company = env.company
        currency = env['res.currency'].create({
            'name': 'PQC', 'symbol': 'PQC', 'rounding': 1.0})
        cls.shop_company = env['res.company'].create({
            'name': 'Second Print Shop', 'currency_id': currency.id})
        env.user.company_ids += cls.shop_company
        return env(context=dict(env.context, allowed_company_ids=[
            cls.shop_company.id, cls.main_company.id]))

    def test_job_belongs_to_the_company_of_the_order(self):
        _spec, estimate, order = self._quotation(with_foil=True)
        self.assertEqual(order.company_id, self.shop_company)
        order.with_context(allowed_company_ids=[
            self.main_company.id, self.shop_company.id]).action_confirm()
        job = self._live_job(estimate)
        self.assertTrue(job.job_code)
        self.assertEqual(job.company_id, self.shop_company)
        self.assertEqual(job.currency_id, self.shop_company.currency_id)
        self.assertEqual(
            job.picking_type_id.warehouse_id.company_id, self.shop_company)
        self.assertEqual(job.bom_id.company_id, self.shop_company)
        self.assertEqual(
            job.outsource_po_line_ids.order_id.company_id, self.shop_company)
