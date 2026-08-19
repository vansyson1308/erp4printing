# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Prentiq Operations Overview — single batched data provider.

One RPC feeds the whole dashboard (§68: no per-card query loops). Every
figure is computed from live records; labels are translated server-side so
the OWL layer stays data-only.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools.misc import format_amount

JOB_STATUS = {
    'draft': ('planned', 'secondary'),
    'confirmed': ('ready', 'info'),
    'progress': ('in_production', 'warning'),
    'to_close': ('in_production', 'warning'),
    'done': ('completed', 'success'),
    'cancel': ('cancelled', 'danger'),
}


class MrpProductionPrentiqOverview(models.Model):
    _inherit = 'mrp.production'

    def _job_status_key(self):
        self.ensure_one()
        return JOB_STATUS.get(self.state, ('planned', 'secondary'))[0]

    @api.model
    def _job_status_labels(self):
        return {
            'planned': self.env._('Planned'),
            'ready': self.env._('Ready'),
            'in_production': self.env._('In Production'),
            'completed': self.env._('Completed'),
            'cancelled': self.env._('Cancelled'),
        }

    @api.model
    def get_prentiq_overview_data(self):
        env = self.env
        _ = env._
        currency = env.company.currency_id
        money = lambda value: format_amount(env, value, currency)  # noqa: E731
        now = fields.Datetime.now()
        week_ahead = now + timedelta(days=7)
        soon = now + timedelta(days=2)

        jobs = self.sudo().search([('is_printing_job', '=', True)])
        active = jobs.filtered(lambda j: j.state in
                               ('draft', 'confirmed', 'progress', 'to_close'))
        done = jobs.filtered(lambda j: j.state == 'done')
        late = active.filtered(
            lambda j: j.date_deadline and j.date_deadline < now)
        due_week = active.filtered(
            lambda j: j.date_deadline and now <= j.date_deadline <= week_ahead)

        quotes = env['sale.order'].sudo().search([
            ('state', 'in', ('draft', 'sent')),
            ('order_line.printing_estimate_id', '!=', False)])
        estimates_waiting = env['printing.estimate'].sudo().search(
            [('state', '=', 'computed')])

        # Jobs must always open in the business-first Print Job views —
        # [False, 'form'] would resolve to the raw manufacturing form
        # (WH/MO identity, Unbuild, technical statusbar).
        job_form_view = env.ref('printing_production.printing_job_form').id
        job_list_view = env.ref(
            'printing_production.mrp_production_list_printing').id
        job_views = [[job_list_view, 'list'], [job_form_view, 'form']]
        jobs_action = {'res_model': 'mrp.production', 'views': job_views}
        kpis = [
            {'label': _('Open Quotes'), 'value': f"{len(quotes)}",
             'sublabel': money(sum(quotes.mapped('amount_untaxed'))),
             'action': {'res_model': 'sale.order',
                        'domain': [('id', 'in', quotes.ids)],
                        'name': _('Open Quotes'),
                        'views': [[False, 'list'], [False, 'form']]}},
            {'label': _('Jobs In Production'), 'value': f"{len(active)}",
             'sublabel': _('%s due this week', len(due_week)),
             'action': {**jobs_action, 'domain': [('id', 'in', active.ids)],
                        'name': _('Jobs In Production')}},
            {'label': _('Late Jobs'), 'value': f"{len(late)}",
             'sublabel': _('deadline passed') if late else _('all on time'),
             'tone': 'danger' if late else 'success',
             'action': {**jobs_action, 'domain': [('id', 'in', late.ids)],
                        'name': _('Late Jobs')}},
            {'label': _('Estimates To Approve'),
             'value': f"{len(estimates_waiting)}",
             'sublabel': _('computed, awaiting decision'),
             'action': {'res_model': 'printing.estimate',
                        'domain': [('id', 'in', estimates_waiting.ids)],
                        'name': _('Estimates To Approve'),
                        'views': [[False, 'list'], [False, 'form']]}},
        ]
        money_kpis = [
            {'label': _('Quoted Value'),
             'value': money(sum(quotes.mapped('amount_untaxed')))},
            {'label': _('Planned Margin (committed jobs)'),
             'value': money(sum((active + done).mapped('planned_margin')))},
            {'label': _('Actual Margin (completed jobs)'),
             'value': money(sum(done.mapped('actual_margin')))},
            {'label': _('Waste Cost'),
             'value': money(sum(jobs.mapped('actual_waste_cost')))},
        ]

        attention = []
        for job in late:
            attention.append({
                'icon': 'fa-exclamation-triangle', 'tone': 'danger',
                'message': _('%(job)s for %(customer)s is past its deadline.',
                             job=job.job_code, customer=job.job_partner_id.name),
                'action': {'res_model': 'mrp.production', 'res_id': job.id,
                           'views': [[job_form_view, 'form']]}})
        for job in active.filtered(
                lambda j: j.date_deadline and now <= j.date_deadline <= soon):
            attention.append({
                'icon': 'fa-clock-o', 'tone': 'warning',
                'message': _('%(job)s is due within 48 hours.',
                             job=job.job_code),
                'action': {'res_model': 'mrp.production', 'res_id': job.id,
                           'views': [[job_form_view, 'form']]}})
        for order in quotes.filtered(lambda q: q.state == 'sent'):
            attention.append({
                'icon': 'fa-paper-plane', 'tone': 'info',
                'message': _('Quote %(order)s is with %(customer)s awaiting '
                             'a decision.', order=order.name,
                             customer=order.partner_id.name),
                'action': {'res_model': 'sale.order', 'res_id': order.id}})
        for estimate in estimates_waiting:
            attention.append({
                'icon': 'fa-calculator', 'tone': 'info',
                'message': _('Estimate %(name)s for %(customer)s is computed '
                             'and awaiting approval.', name=estimate.name,
                             customer=estimate.partner_id.name),
                'action': {'res_model': 'printing.estimate',
                           'res_id': estimate.id}})
        for job in done:
            if job.planned_total_cost and abs(job.cost_variance) \
                    > 0.15 * job.planned_total_cost:
                attention.append({
                    'icon': 'fa-line-chart', 'tone': 'warning',
                    'message': _('%(job)s closed with a cost variance of '
                                 '%(amount)s vs estimate.',
                                 job=job.job_code,
                                 amount=money(job.cost_variance)),
                    'action': {'res_model': 'mrp.production',
                               'res_id': job.id,
                               'views': [[job_form_view, 'form']]}})
        attention = attention[:6]

        labels = self._job_status_labels()
        pipeline = []
        for key in ('planned', 'ready', 'in_production', 'completed'):
            members = jobs.filtered(lambda j: j._job_status_key() == key)
            pipeline.append({
                'key': key, 'label': labels[key], 'count': len(members),
                'action': {**jobs_action, 'domain': [('id', 'in', members.ids)],
                           'name': labels[key]}})

        cards = []
        for job in jobs.sorted('id', reverse=True)[:8]:
            status_key, tone = JOB_STATUS.get(job.state,
                                              ('planned', 'secondary'))
            cards.append({
                'id': job.id,
                'job_code': job.job_code or job.name,
                'customer': job.job_partner_id.name or '',
                'title': job.printing_spec_id.title or job.product_id.name,
                'quantity': f"{job.product_qty:,.0f}",
                'deadline': (fields.Datetime.context_timestamp(
                    self, job.date_deadline).strftime('%d %b')
                    if job.date_deadline else ''),
                'status': labels[status_key],
                'tone': tone,
                'margin': money(job.actual_margin if job.state == 'done'
                                else job.planned_margin),
                'margin_label': (_('actual margin') if job.state == 'done'
                                 else _('planned margin')),
            })

        return {
            'job_form_view_id': job_form_view,
            'title': _('Printing Operations Overview'),
            'company': env.company.name,
            'kpis': kpis,
            'money_kpis': money_kpis,
            'attention': attention,
            'attention_empty': _('All clear — no exceptions need attention.'),
            'attention_title': _('Attention Needed'),
            'pipeline_title': _('Production Pipeline'),
            'pipeline': pipeline,
            'jobs_title': _('Recent Jobs'),
            'jobs': cards,
            'no_jobs': _('No print jobs yet. Confirm a quotation with a '
                         'committed estimate option to create the first '
                         'job.'),
        }
