# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestSnapshotGuard(PrintingProductionCommon):

    def test_rows_cannot_be_added(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        bom = job.bom_id
        with self.assertRaises(UserError):
            self.env['mrp.bom.line'].create({
                'bom_id': bom.id, 'product_id': self.paper.id,
                'product_qty': 1.0})
        with self.assertRaises(UserError):
            self.env['mrp.routing.workcenter'].create({
                'bom_id': bom.id, 'name': 'Extra pass',
                'workcenter_id': self.wc_cut.id})
        with self.assertRaises(UserError):
            self.env['mrp.bom.byproduct'].create({
                'bom_id': bom.id, 'product_id': self.paper.id,
                'product_qty': 1.0})

    def test_context_key_of_a_client_does_not_unlock(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        for value in (True, 1, 'SNAPSHOT_GENERATOR'):
            bom = job.bom_id.with_context(printing_generator=value)
            with self.assertRaises(UserError):
                bom.product_qty = 999
            with self.assertRaises(UserError):
                bom.bom_line_ids.product_qty = 1
            with self.assertRaises(UserError):
                bom.is_printing_snapshot = False

    def test_snapshot_is_not_deleted(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_cancel()
        with self.assertRaisesRegex(UserError, 'production snapshot'):
            job.bom_id.unlink()

    def test_copy_is_an_ordinary_bom(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        copy = job.bom_id.copy()
        self.assertFalse(copy.is_printing_snapshot)
        self.assertEqual(len(copy.operation_ids), 3)
        copy.product_qty = 10
        copy.bom_line_ids.product_qty = 1
