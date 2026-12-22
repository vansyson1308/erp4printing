# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import PrintingProductionCommon


@tagged('post_install', '-at_install', 'printing_production')
class TestArtworkGate(PrintingProductionCommon):

    def test_unapproved_job_cannot_progress_by_any_route(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_assign()
        first = job.workorder_ids.sorted('id')[0]
        with self.assertRaises(UserError):
            job.button_mark_done()
        with self.assertRaises(UserError):
            job.qty_producing = job.product_qty
        with self.assertRaises(UserError):
            job.action_start()
        with self.assertRaises(UserError):
            first.button_finish()
        with self.assertRaises(UserError):
            first.action_mark_as_done()
        with self.assertRaises(UserError):
            first.set_state('progress')
        with self.assertRaises(UserError):
            first.duration = 30.0
        self.assertEqual(job.state, 'confirmed')
        self.assertNotIn(first.state, ('progress', 'done'))

    def test_family_without_gate_runs_unapproved(self):
        self.family.require_artwork_gate = False
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_assign()
        job.workorder_ids.sorted('id')[0].button_start()
        self.assertEqual(job.state, 'progress')

    def test_revoke_before_start(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_assign()
        job.action_approve_artwork()
        job.action_revoke_artwork()
        self.assertFalse(job.artwork_approved)
        self.assertFalse(job.artwork_approved_by)
        self.assertFalse(job.artwork_approved_at)
        self.assertTrue(job.message_ids.filtered(
            lambda m: 'withdrawn' in (m.body or '')))
        with self.assertRaises(UserError):
            job.workorder_ids.sorted('id')[0].button_start()

    def test_revoke_refused_once_started(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_assign()
        job.action_approve_artwork()
        job.workorder_ids.sorted('id')[0].button_start()
        with self.assertRaises(UserError):
            job.action_revoke_artwork()
        with self.assertRaises(UserError):
            job.write({'artwork_approved': False})
        self.assertTrue(job.artwork_approved)

    def test_revoke_is_a_production_decision(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        sales = self._user(
            'artwork_sales', 'printing_core.group_printing_estimator',
            'sales_team.group_sale_salesman')
        with self.assertRaises(UserError):
            job.with_user(sales).action_revoke_artwork()

    def test_operator_completes_job(self):
        """Operators only read BoMs and never estimates; closing the job must
        still archive the snapshot and log the event."""
        _spec, _estimate, _order, job = self._confirmed_job()
        job.action_approve_artwork()
        self.env.flush_all()
        operated = job.with_user(self._operator())
        operated.action_assign()
        operated.qty_producing = job.product_qty
        operated.move_raw_ids.picked = True
        operated.button_mark_done()
        self.assertEqual(job.state, 'done')
        self.assertFalse(job.bom_id.active)

    def test_job_identity_is_not_writable_over_rpc(self):
        _spec, _estimate, order, job = self._confirmed_job()
        _spec, other, _order, _job = self._confirmed_job()
        sales = self._user(
            'identity_sales', 'printing_core.group_printing_estimator',
            'sales_team.group_sale_salesman_all_leads')
        attempts = {
            'artwork_required': False,
            'is_printing_job': False,
            'job_code': 'FREE',
            'printing_spec_id': other.spec_id.id,
            'printing_estimate_option_id': other.committed_option_id.id,
            'sale_line_id': other.sale_order_id.order_line.id,
            'artwork_approved_by': sales.id,
            'artwork_approved_at': '2020-01-01 00:00:00',
        }
        self.env.flush_all()
        for user in (sales, self._operator()):
            for name, value in attempts.items():
                with self.subTest(user=user.login, field=name), \
                        self.assertRaises(UserError):
                    job.with_user(user).write({name: value})
        self.assertTrue(job.artwork_required)
        self.assertEqual(job.sale_line_id, order.order_line)

    def test_print_job_is_not_created_by_hand(self):
        _spec, estimate, _order, _job = self._confirmed_job()
        vals = {'product_id': self.paper.id, 'product_qty': 10}
        orders = self.env['mrp.production'].with_user(self._operator())
        self.assertFalse(orders.create(dict(vals)).is_printing_job)
        with self.assertRaises(UserError):
            orders.create(dict(vals, is_printing_job=True))
        with self.assertRaises(UserError):
            orders.with_context(
                default_printing_estimate_option_id=(
                    estimate.committed_option_id.id)).create(dict(vals))

    def test_approval_records_who_and_when(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        operator = self._operator()
        self.env.flush_all()
        job.with_user(operator).artwork_approved = True
        self.assertEqual(job.artwork_approved_by, operator)
        self.assertTrue(job.artwork_approved_at)
        job.with_user(operator).artwork_approved = False
        self.assertFalse(job.artwork_approved_by)
        self.assertFalse(job.artwork_approved_at)

    def test_unapproved_job_takes_no_started_work_order_or_time(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        first = job.workorder_ids.sorted('id')[0]
        with self.assertRaises(UserError):
            self.env['mrp.workorder'].create({
                'name': 'Sneaked in', 'production_id': job.id,
                'workcenter_id': self.wc_cut.id, 'state': 'progress'})
        log = {
            'workcenter_id': first.workcenter_id.id,
            'loss_id': self.env.ref('mrp.block_reason7').id,
            'date_start': '2026-01-05 08:00:00',
            'date_end': '2026-01-05 09:00:00',
        }
        with self.assertRaises(UserError):
            first.time_ids = [Command.create(log)]
        loose = self.env['mrp.workcenter.productivity'].create(log)
        with self.assertRaises(UserError):
            loose.workorder_id = first
        job.action_approve_artwork()
        loose.workorder_id = first
        self.assertAlmostEqual(first.duration, 60.0, delta=0.1)

    def test_approval_covers_the_waiting_parts_of_the_job(self):
        _spec, _estimate, _order, job = self._confirmed_job()
        backorder = self._split_job(job, 2000)
        self.assertTrue(backorder.artwork_approved)
        rest = backorder._split_productions(
            {backorder: [1000, 2000]}) - backorder
        self.assertEqual(len(rest), 1)
        operator = self._operator()
        self.env.flush_all()
        backorder.with_user(operator).action_revoke_artwork()
        self.assertFalse(backorder.artwork_approved)
        self.assertFalse(rest.artwork_approved)
        self.assertTrue(job.artwork_approved, "already produced")
        self.assertTrue(rest.message_ids.filtered(
            lambda m: 'withdrawn' in (m.body or '')))
        rest.with_user(operator).action_approve_artwork()
        self.assertTrue(backorder.artwork_approved)
        self.assertEqual(backorder.artwork_approved_by, operator)
