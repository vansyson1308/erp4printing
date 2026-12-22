# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Prentiq Operations Overview and shop-floor presentation fields.

One RPC feeds the whole dashboard (§68: no per-card query loops). Every
figure is computed from live records; labels are translated and numbers and
dates formatted server-side so the OWL layer stays data-only.

Records are searched with the caller's own rights: a figure on a tile always
equals what the same user finds behind it. `sudo()` is limited to reading
labels of records the user was already allowed to find.
"""
from collections import defaultdict
from datetime import datetime

from dateutil.relativedelta import relativedelta
import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools.misc import format_amount, format_date, formatLang

JOB_STATUS = {
    'draft': ('planned', 'secondary'),
    'confirmed': ('ready', 'info'),
    'progress': ('in_production', 'warning'),
    'to_close': ('in_production', 'warning'),
    'done': ('completed', 'success'),
    'cancel': ('cancelled', 'danger'),
}
WORKORDER_RANK = {
    'progress': 1, 'ready': 2, 'blocked': 3, 'done': 4, 'cancel': 5}
ACTIVE_STATES = ('draft', 'confirmed', 'progress', 'to_close')
BOARD_LIMIT = 10      # job cards shown
COMPLETED_LIMIT = 4   # of which recently completed ones, when there is room
ITEM_LIMIT = 3        # records named per attention group; the rest is counted
OVERSPEND_RATIO = 0.15


class MrpProductionPrentiqOverview(models.Model):
    _inherit = 'mrp.production'

    job_spec_brief = fields.Text(
        compute='_compute_job_spec_brief', string='Job Instructions',
        help="What to make, read from the specification: size, pages, paper, "
             "colours, finishing and notes.")
    # compute_sudo: read by people without rights on work orders.
    job_progress = fields.Char(
        compute='_compute_job_progress', compute_sudo=True,
        string='Job Progress')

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

    def get_formview_id(self, access_uid=None):
        """Opening a print job from any link (purchase line, work order,
        activity) lands on the Print Job form, not the raw MO form."""
        if len(self) == 1 and self.is_printing_job:
            return self.env.ref('printing_production.printing_job_form').id
        return super().get_formview_id(access_uid=access_uid)

    # ------------------------------------------------------------------
    # Shop-floor texts
    # ------------------------------------------------------------------

    @api.model
    def _format_number(self, value, digits=0):
        return formatLang(self.env, value or 0.0, digits=digits)

    @api.model
    def _format_day(self, value):
        """Day and month, short, the way the reader's language writes it."""
        return format_date(
            self.env, value,
            # Translators: a date pattern, 'dd/MM' gives 15/01.
            date_format=self.env._('d MMM'))

    @api.model
    def _format_size(self, width, height):
        """'148 × 210 mm', with a decimal only when the size has one and
        never a thousands separator, which reads as a decimal elsewhere."""
        def side(value):
            return formatLang(self.env, value, grouping=False,
                              digits=0 if value == int(value) else 1)
        return self.env._(
            "%(width)s × %(height)s mm", width=side(width),
            height=side(height)) if width and height else ''

    @api.depends(
        'printing_spec_id.finished_width_mm',
        'printing_spec_id.finished_height_mm',
        'printing_spec_id.open_width_mm', 'printing_spec_id.open_height_mm',
        'printing_spec_id.pages', 'printing_spec_id.bleed_mm',
        'printing_spec_id.notes', 'printing_spec_id.component_ids',
        'printing_spec_id.finishing_ids')
    @api.depends_context('lang')
    def _compute_job_spec_brief(self):
        _ = self.env._
        for production in self:
            spec = production.sudo().printing_spec_id
            if not spec:
                production.job_spec_brief = False
                continue
            lines = []
            finished = self._format_size(
                spec.finished_width_mm, spec.finished_height_mm)
            if finished:
                lines.append(_("Finished size: %s", finished))
            opened = self._format_size(spec.open_width_mm, spec.open_height_mm)
            if opened:
                lines.append(_("Open size: %s", opened))
            if spec.pages:
                lines.append(_("Pages: %s", spec.pages))
            if spec.bleed_mm:
                lines.append(_("Bleed: %s mm", self._format_number(
                    spec.bleed_mm, 0 if spec.bleed_mm == int(spec.bleed_mm)
                    else 1)))
            roles = dict(spec.component_ids._fields['role']
                         ._description_selection(self.env))
            for component in spec.component_ids:
                lines.append(_(
                    "%(role)s: %(paper)s, colours %(front)s/%(back)s",
                    role=roles.get(component.role, component.role),
                    paper=component.material_id.name,
                    front=component.colours_front,
                    back=component.colours_back)
                    + (f" ({component.notes})" if component.notes else ''))
            scopes = dict(spec.finishing_ids._fields['apply_to']
                          ._description_selection(self.env))
            for finishing in spec.finishing_ids:
                lines.append(
                    f"• {finishing.process_id.name} – "
                    f"{scopes.get(finishing.apply_to, finishing.apply_to)}"
                    + (f" ({finishing.notes})" if finishing.notes else ''))
            if spec.notes:
                lines.append(spec.notes)
            production.job_spec_brief = "\n".join(lines)

    def _job_due(self):
        """(text, tone) of the due date in words: '3 days late', 'due today'.
        Late is said in words, never by colour alone."""
        self.ensure_one()
        _ = self.env._
        if self.state in ('done', 'cancel'):
            return self._format_day(self.date_deadline), 'secondary'
        if not self.date_deadline:
            # Neither late nor on time: it would never turn up anywhere.
            return _('no due date'), 'warning'
        due = fields.Datetime.context_timestamp(self, self.date_deadline)
        days = (due.date() - fields.Date.context_today(self)).days
        if days < -1:
            return _('%s days late', self._format_number(-days)), 'danger'
        if days == -1:
            return _('1 day late'), 'danger'
        if days == 0:
            if self.date_deadline < fields.Datetime.now():
                return _('late since today'), 'danger'
            return _('due today'), 'warning'
        if days == 1:
            return _('due tomorrow'), 'warning'
        return _('due %s', self._format_day(self.date_deadline)), 'secondary'

    def _job_artwork_waiting(self):
        self.ensure_one()
        return bool(self.is_printing_job and self.artwork_required
                    and not self.artwork_approved
                    and self.state in ACTIVE_STATES)

    def _job_current_step(self):
        """Where the job stands now: the running operation, else the next."""
        self.ensure_one()
        if self._job_artwork_waiting():
            return self.env._('Waiting for artwork approval')
        pending = self.workorder_ids.filtered(
            lambda w: w.state not in ('done', 'cancel'))
        step = pending.filtered(lambda w: w.state == 'progress')[:1]
        if step:
            return self.env._(
                "Now: %(operation)s · %(machine)s", operation=step.name,
                machine=step.workcenter_id.name)
        step = pending[:1]
        if step:
            return self.env._(
                "Next: %(operation)s · %(machine)s", operation=step.name,
                machine=step.workcenter_id.name)
        return ''

    @api.depends(
        'state', 'artwork_required', 'artwork_approved',
        'workorder_ids.state', 'workorder_ids.name',
        'workorder_ids.workcenter_id.name')
    @api.depends_context('lang')
    def _compute_job_progress(self):
        for production in self:
            operations = production.workorder_ids.filtered(
                lambda w: w.state != 'cancel')
            if not operations:
                production.job_progress = False
                continue
            done = operations.filtered(lambda w: w.state == 'done')
            texts = [self.env._(
                "%(done)s of %(total)s operations done",
                done=len(done), total=len(operations))]
            step = production._job_current_step()
            if step:
                texts.append(step)
            production.job_progress = " — ".join(texts)

    # ------------------------------------------------------------------
    # Job ticket
    # ------------------------------------------------------------------

    def get_job_ticket_components(self):
        """Rows of the ticket's paper table. Sheet counts (good + overs) are
        the ones the committed estimate was built on; they are left out when
        the job runs another quantity (backorder) and would be misleading."""
        self.ensure_one()
        job = self.sudo()
        components = job.printing_spec_id.component_ids
        option = job.printing_estimate_option_id
        trace = (option.calc_trace or {}).get('components') or []
        sheets_known = (len(trace) == len(components)
                        and option.quantity == job.product_qty)
        rows = []
        for index, component in enumerate(components):
            sheets = trace[index] if sheets_known else {}
            material = component.material_id
            rows.append({
                'component': component,
                'sheet_size': self._format_size(
                    material.sheet_width_mm, material.sheet_height_mm),
                'ups': sheets.get('ups'),
                'net_sheets': sheets.get('net_sheets'),
                'waste_sheets': sheets.get('waste_sheets'),
                'total_sheets': sheets.get('total_sheets'),
            })
        return rows

    def get_job_ticket_url(self):
        """Address behind the ticket's QR code: the job, on a phone."""
        self.ensure_one()
        return (f"{self.get_base_url()}/odoo/action-printing_production."
                f"action_printing_jobs/{self.id}")

    # ------------------------------------------------------------------
    # Overview
    # ------------------------------------------------------------------

    @api.model
    def _overview_job_domain(self, extra=()):
        return [('is_printing_job', '=', True),
                ('company_id', 'in', self.env.companies.ids), *extra]

    @api.model
    def _overview_job_action(self, name, extra):
        # Jobs must always open in the business-first Print Job views —
        # [False, 'form'] would resolve to the raw manufacturing form
        # (WH/MO identity, Unbuild, technical statusbar).
        ref = self.env.ref
        return {
            'name': name,
            'res_model': 'mrp.production',
            'domain': self._overview_job_domain(extra),
            'views': [
                [ref('printing_production.mrp_production_list_printing').id,
                 'list'],
                [ref('printing_production.printing_job_view_kanban').id,
                 'kanban'],
                [ref('printing_production.printing_job_form').id, 'form']],
            'search_view_id': [
                ref('printing_production.printing_job_view_search').id,
                'search'],
        }

    @api.model
    def _overview_job_form_action(self, job):
        return {
            'res_model': 'mrp.production', 'res_id': job.id,
            'views': [[self.env.ref(
                'printing_production.printing_job_form').id, 'form']]}

    @api.model
    def _overview_month_starts(self):
        """Start of this and of last month in the user's timezone, as naive
        UTC datetimes."""
        today = fields.Date.context_today(self)
        first = datetime(today.year, today.month, 1)
        return tuple(
            self.env.tz.localize(day).astimezone(pytz.utc).replace(tzinfo=None)
            for day in (first, first - relativedelta(months=1)))

    @api.model
    def _overview_company_amount(self, amounts):
        """Sum of (currency, amount) pairs in the company currency."""
        company = self.env.company
        today = fields.Date.context_today(self)
        return sum(
            currency._convert(amount, company.currency_id, company, today)
            if currency and currency != company.currency_id else amount
            for currency, amount in amounts)

    @api.model
    def get_prentiq_overview_data(self):
        """Whole dashboard payload. Production figures for every printing
        user; prices, margins and quotations for estimators and managers."""
        user = self.env.user
        if not user.has_group('printing_core.group_printing_user'):
            # Public method: any logged-in user, portal customers included,
            # can reach it over RPC.
            raise AccessError(self.env._(
                "The operations overview is reserved for printing users."))
        commercial = user.has_group('printing_core.group_printing_estimator')
        _ = self.env._
        companies = self.env.companies

        production = self._overview_production()
        data = {
            'title': _('Printing Operations Overview'),
            'company': ", ".join(companies.mapped('name')),
            'kpis': production['kpis'],
            'kpi_sections': [{
                'title': _('Production'),
                'keys': ['late', 'due', 'artwork', 'active']}],
            'money_kpis': [],
            'attention': production['attention'],
            'attention_title': _('Attention Needed'),
            'attention_empty': _('All clear — no exceptions need attention.'),
            'pipeline_title': _('Production Pipeline'),
            'pipeline': production['pipeline'],
            'jobs_title': _('Job Board — next due first'),
            'jobs': self._overview_board(commercial),
            'all_jobs': {
                'label': _('All jobs'),
                'action': self._overview_job_action(_('Print Jobs'), [])},
            'no_jobs': _('No print jobs yet. Confirm a quotation with a '
                         'committed estimate option to create the first '
                         'job.'),
            'shortcuts': self._overview_shortcuts(),
            'setup': False,
        }
        if commercial:
            sales = self._overview_sales()
            money = self._overview_money()
            # Historical contract: quotes, active jobs, late jobs, estimates.
            quotes, estimates = sales['kpis']
            active, late, *others = data['kpis']
            data['kpis'] = [quotes, active, late, estimates, *others]
            data['money_kpis'] = money['kpis']
            data['kpi_sections'].append({
                'title': _('Sales and Money'),
                'keys': ['quotes', 'estimates', 'in_hand', 'margin',
                         'waste']})
            data['attention'] += sales['attention'] + money['attention']
            if not data['jobs']:
                data['setup'] = self._overview_setup()
        return data

    @api.model
    def _overview_production(self):
        _ = self.env._
        number = self._format_number
        counts = dict(self._read_group(
            self._overview_job_domain(), ['state'], ['__count']))
        active_count = sum(counts.get(state, 0) for state in ACTIVE_STATES)
        running = counts.get('progress', 0) + counts.get('to_close', 0)

        active = [('state', 'in', list(ACTIVE_STATES))]
        # Relative dates, so that a list opened from a screen that has been
        # standing for an hour still shows what is late *now*.
        late = [*active, ('date_deadline', '<', 'now')]
        due_week = [*active, ('date_deadline', '>=', 'now'),
                    ('date_deadline', '<', 'now +7d')]
        due_soon = [*active, ('date_deadline', '>=', 'now'),
                    ('date_deadline', '<', 'now +2d')]
        artwork = [*active, ('artwork_required', '=', True),
                   ('artwork_approved', '=', False)]
        undated = [*active, ('date_deadline', '=', False)]
        late_count, week_count, soon_count, artwork_count, undated_count = (
            self.search_count(self._overview_job_domain(extra))
            for extra in (late, due_week, due_soon, artwork, undated))

        # A job without a due date cannot be late, but it is not on time
        # either: never reassure while there is one.
        if late_count:
            late_text = _('deadline passed')
            late_icon, late_tone = 'fa-exclamation-triangle', 'danger'
        elif undated_count:
            late_text = _('%s without a due date', number(undated_count))
            late_icon, late_tone = 'fa-calendar-times-o', 'warning'
        else:
            late_text = _('all on time')
            late_icon, late_tone = 'fa-check', 'success'

        kpis = [
            {'key': 'active', 'label': _('Active Jobs'),
             'value': number(active_count),
             'sublabel': _('%s in production now', number(running)),
             'action': self._overview_job_action(_('Active Jobs'), active)},
            {'key': 'late', 'label': _('Late Jobs'),
             'value': number(late_count),
             'sublabel': late_text, 'icon': late_icon, 'tone': late_tone,
             'action': self._overview_job_action(_('Late Jobs'), late)},
            {'key': 'due', 'label': _('Due In 7 Days'),
             'value': number(week_count),
             'sublabel': _('%s within 48 hours', number(soon_count)),
             'action': self._overview_job_action(
                 _('Due In 7 Days'), due_week)},
            {'key': 'artwork', 'label': _('Waiting For Artwork'),
             'value': number(artwork_count),
             'sublabel': _('cannot start until approved') if artwork_count
                         else _('no job is held'),
             'icon': 'fa-pause-circle' if artwork_count else 'fa-check',
             'tone': 'warning' if artwork_count else 'success',
             'action': self._overview_job_action(
                 _('Waiting For Artwork'), artwork)},
        ]

        attention = []
        for key, icon, tone, title, count, extra in (
                ('late', 'fa-exclamation-triangle', 'danger',
                 _('Late jobs'), late_count, late),
                ('due', 'fa-clock-o', 'warning',
                 _('Due within 48 hours'), soon_count, due_soon),
                ('artwork', 'fa-pause-circle', 'warning',
                 _('Waiting for artwork approval'), artwork_count, artwork),
                ('no_due_date', 'fa-calendar-times-o', 'warning',
                 _('No due date'), undated_count, undated)):
            if not count:
                continue
            jobs = self.search(self._overview_job_domain(extra),
                               order='date_deadline, id', limit=ITEM_LIMIT)
            attention.append(self._overview_group(
                key, icon, tone, title, count,
                self._overview_job_action(title, extra),
                [self._overview_job_item(
                    job, job.job_status_label if key == 'no_due_date'
                    else job._job_due()[0]) for job in jobs]))

        labels = self._job_status_labels()
        states = defaultdict(list)
        for state, (key, _tone) in JOB_STATUS.items():
            states[key].append(state)
        pipeline = [{
            'key': key, 'label': labels[key],
            'count': sum(counts.get(state, 0) for state in states[key]),
            'count_label': number(
                sum(counts.get(state, 0) for state in states[key])),
            'action': self._overview_job_action(
                labels[key], [('state', 'in', states[key])]),
        } for key in ('planned', 'ready', 'in_production', 'completed')]
        return {'kpis': kpis, 'attention': attention, 'pipeline': pipeline}

    @api.model
    def _overview_group(self, key, icon, tone, title, count, action, items):
        """One 'what waits for whom' block. It always states the full count
        and says how many records are not named."""
        hidden = count - len(items)
        return {
            'key': key, 'icon': icon, 'tone': tone, 'title': title,
            'count': self._format_number(count), 'items': items,
            'action': action,
            'more': (self.env._('Show %s more', self._format_number(hidden))
                     if hidden > 0 else ''),
        }

    @api.model
    def _overview_job_item(self, job, detail):
        customer = job.sudo().job_partner_id.name
        return {
            'label': f"{job.job_code or job.name} · {customer}" if customer
                     else job.job_code or job.name,
            'detail': detail,
            'action': self._overview_job_form_action(job)}

    @api.model
    def _overview_sales(self):
        _ = self.env._
        number = self._format_number
        currency = self.env.company.currency_id
        company_ids = self.env.companies.ids
        attention = []

        quote_count, quote_value = 0, 0.0
        quote_domain = [
            ('company_id', 'in', company_ids),
            ('state', 'in', ['draft', 'sent']),
            ('order_line.printing_estimate_id', '!=', False)]
        SaleOrder = self.env['sale.order']
        # An estimator without sales rights sees no quotation figures: the
        # tile would open on an access error.
        can_sell = SaleOrder.has_access('read')
        if can_sell:
            rows = SaleOrder._read_group(
                quote_domain, ['currency_id'],
                ['__count', 'amount_untaxed:sum'])
            quote_count = sum(row[1] for row in rows)
            quote_value = self._overview_company_amount(
                (row[0], row[2]) for row in rows)
        quotes_kpi = {
            'key': 'quotes', 'label': _('Open Quotes'),
            'value': number(quote_count) if can_sell else '–',
            'sublabel': format_amount(self.env, quote_value, currency)
                        if can_sell else _('no access to sales orders'),
            'action': can_sell and {
                'name': _('Open Quotes'), 'res_model': 'sale.order',
                'domain': quote_domain,
                'views': [[False, 'list'], [False, 'kanban'],
                          [False, 'form']]}}

        sent_domain = [*quote_domain, ('state', '=', 'sent')]
        sent_count = SaleOrder.search_count(sent_domain) if can_sell else 0
        if sent_count:
            title = _('Quotes waiting for the customer')
            orders = SaleOrder.search(
                sent_domain, order='date_order, id', limit=ITEM_LIMIT)
            attention.append(self._overview_group(
                'quotes', 'fa-paper-plane', 'info', title, sent_count,
                {**quotes_kpi['action'], 'name': title,
                 'domain': sent_domain},
                [{'label': f"{order.name} · {order.partner_id.name}",
                  'detail': (
                      _('expired') if order.is_expired
                      else _('valid until %s', self._format_day(
                          order.validity_date)) if order.validity_date
                      else format_amount(
                          self.env, order.amount_untaxed, order.currency_id)),
                  'action': {'res_model': 'sale.order', 'res_id': order.id}}
                 for order in orders]))

        Estimate = self.env['printing.estimate']
        # An estimate without a company is shared by all of them.
        estimate_domain = [('company_id', 'in', [*company_ids, False]),
                           ('state', '=', 'computed')]
        estimate_count = Estimate.search_count(estimate_domain)
        estimate_action = {
            'name': _('Estimates To Approve'),
            'res_model': 'printing.estimate', 'domain': estimate_domain,
            'views': [[False, 'list'], [False, 'kanban'], [False, 'form']]}
        if estimate_count:
            estimates = Estimate.search(
                estimate_domain, order='id', limit=ITEM_LIMIT)
            attention.append(self._overview_group(
                'estimates', 'fa-calculator', 'info',
                _('Estimates waiting for approval'), estimate_count,
                estimate_action,
                [{'label': f"{estimate.name} · {estimate.partner_id.name}",
                  'detail': estimate.sudo().spec_id.title or '',
                  'action': {'res_model': 'printing.estimate',
                             'res_id': estimate.id}}
                 for estimate in estimates]))
        return {
            'kpis': [quotes_kpi, {
                'key': 'estimates', 'label': _('Estimates To Approve'),
                'value': number(estimate_count),
                'sublabel': _('computed, awaiting decision')
                            if estimate_count else _('nothing to decide'),
                'action': estimate_action}],
            'attention': attention,
        }

    @api.model
    def _overview_job_amount(self, jobs, field):
        """Sum of a cost figure over jobs of several companies. Planned and
        actual ones are in the currency of the job's own company."""
        return self._overview_company_amount(
            (job.sudo().company_id.currency_id, job[field]) for job in jobs)

    @api.model
    def _overview_month_result(self, jobs):
        """A completed job without a posted invoice has cost but no revenue
        yet, or only a down payment. Counting it would report every fresh
        delivery as a loss, so margin covers invoiced jobs only."""
        invoiced = jobs.filtered('job_is_invoiced')
        return {
            'invoiced': len(invoiced),
            'margin': self._overview_job_amount(invoiced, 'actual_margin'),
            'waste': self._overview_job_amount(jobs, 'actual_waste_cost'),
        }

    @api.model
    def _overview_in_hand(self):
        """(price, planned margin) still to be made: the committed options of
        the active jobs. Of a split job only the part that is not completed
        yet counts."""
        # sudo: amounts of options behind jobs the user was allowed to find.
        jobs = self.search(self._overview_job_domain([
            ('state', 'in', list(ACTIVE_STATES)),
            ('printing_estimate_option_id', '!=', False)])).sudo()
        parts = [(job.company_id.currency_id, job.printing_estimate_option_id,
                  job._get_job_share() * job._get_planned_currency_rate())
                 for job in jobs]
        return tuple(
            self._overview_company_amount(
                (currency, option[field] * share)
                for currency, option, share in parts)
            for field in ('price_total', 'margin_amount'))

    @api.model
    def _overview_money(self):
        _ = self.env._
        currency = self.env.company.currency_id

        def money(value):
            return format_amount(self.env, value, currency)

        month_start, previous_start = self._overview_month_starts()
        done = self.search(self._overview_job_domain([
            ('state', '=', 'done'), ('date_finished', '>=', previous_start)]),
            order='date_finished desc, id desc')
        this_month = done.filtered(lambda j: j.date_finished >= month_start)
        now, before = (self._overview_month_result(jobs)
                       for jobs in (this_month, done - this_month))

        in_hand, planned_margin = self._overview_in_hand()

        kpis = [
            {'key': 'in_hand', 'label': _('Orders In Hand'),
             'value': money(in_hand),
             'sublabel': _('planned margin %s', money(planned_margin))},
            {'key': 'margin', 'label': _('Actual Margin This Month'),
             'value': money(now['margin']),
             'tone': 'danger' if now['margin'] < 0 else '',
             'icon': 'fa-arrow-down' if now['margin'] < 0 else '',
             'sublabel': _(
                 '%(count)s invoiced jobs · last month %(amount)s',
                 count=self._format_number(now['invoiced']),
                 amount=money(before['margin']))},
            {'key': 'waste', 'label': _('Waste This Month'),
             'value': money(now['waste']),
             'sublabel': _('last month %s', money(before['waste']))},
        ]

        attention = []
        # Invoicing is read with sudo because managers without accounting or
        # sales rights must still see that money is waiting; only job ids and
        # labels leave this method.
        to_invoice = self.sudo().search(self._overview_job_domain([
            ('state', '=', 'done'),
            ('sale_line_id.invoice_status', '=', 'to invoice')]),
            order='date_finished, id')
        if to_invoice:
            title = _('Completed, not invoiced')
            attention.append(self._overview_group(
                'to_invoice', 'fa-file-text-o', 'warning', title,
                len(to_invoice),
                self._overview_job_action(
                    title, [('id', 'in', to_invoice.ids)]),
                [self._overview_job_item(job, _(
                    'completed %s', self._format_day(job.date_finished)))
                 for job in to_invoice[:ITEM_LIMIT]]))

        review = []
        for job in done:
            if job.job_is_invoiced and job.actual_margin < 0:
                review.append((job, _('lost %s', money(
                    -self._overview_job_amount(job, 'actual_margin')))))
            elif (job.planned_total_cost and job.cost_variance
                    > OVERSPEND_RATIO * job.planned_total_cost):
                review.append((job, _('cost %s over plan',
                                      money(self._overview_job_amount(
                                          job, 'cost_variance')))))
        if review:
            title = _('Jobs that cost more than planned')
            attention.append(self._overview_group(
                'review', 'fa-line-chart', 'danger', title, len(review),
                self._overview_job_action(
                    title, [('id', 'in', [job.id for job, _d in review])]),
                [self._overview_job_item(job, detail)
                 for job, detail in review[:ITEM_LIMIT]]))
        return {'kpis': kpis, 'attention': attention}

    @api.model
    def _overview_board(self, commercial):
        """Active jobs by due date, then the latest completed ones."""
        jobs = self.search(
            self._overview_job_domain([('state', 'in', list(ACTIVE_STATES))]),
            order='date_deadline, id', limit=BOARD_LIMIT)
        room = min(BOARD_LIMIT - len(jobs), COMPLETED_LIMIT)
        if room:
            jobs += self.search(
                self._overview_job_domain([('state', '=', 'done')]),
                order='date_finished desc, id desc', limit=room)
        labels = self._job_status_labels()
        cards = []
        for job in jobs.sudo():
            status_key, tone = JOB_STATUS.get(
                job.state, ('planned', 'secondary'))
            due, due_tone = job._job_due()
            card = {
                'id': job.id,
                'job_code': job.job_code or job.name,
                'customer': job.job_partner_id.name or '',
                'title': job.printing_spec_id.title or job.product_id.name,
                'quantity': self._format_number(job.product_qty),
                'due': due,
                'due_tone': due_tone,
                'status': labels[status_key],
                'tone': tone,
                'step': job._job_current_step(),
                'result': '',
                'result_tone': '',
                'action': self._overview_job_form_action(job),
            }
            if commercial:
                card.update(self._overview_card_result(job))
            cards.append(card)
        return cards

    @api.model
    def _overview_card_result(self, job):
        _ = self.env._
        currency = self.env.company.currency_id
        if job.state != 'done':
            planned = self._overview_job_amount(job, 'planned_margin')
            return {'result': _('planned margin %s', format_amount(
                self.env, planned, currency))}
        if not job.job_is_invoiced:
            return {'result': _('not fully invoiced yet')}
        margin = self._overview_job_amount(job, 'actual_margin')
        if margin < 0:
            return {'result': _('lost %s', format_amount(
                self.env, -margin, currency)),
                'result_tone': 'danger'}
        return {'result': _('earned %s', format_amount(
            self.env, margin, currency)),
            'result_tone': 'success'}

    @api.model
    def _overview_shortcuts(self):
        shortcuts = []
        user = self.env.user
        if user.has_group('printing_core.group_printing_production'):
            shortcuts.append({
                'label': self.env._('Work Orders'), 'icon': 'fa-play-circle-o',
                'action': {'xmlid':
                           'printing_production.action_printing_workorders'}})
        if user.has_group('printing_core.group_printing_estimator'):
            shortcuts.append({
                'label': self.env._('New Specification'), 'icon': 'fa-plus',
                'action': {'res_model': 'printing.spec',
                           'views': [[False, 'form']]}})
        return shortcuts

    @api.model
    def _overview_setup(self):
        """First-run checklist shown until the first job exists."""
        _ = self.env._
        steps = []
        for model, domain, title, help_text, xmlid in (
                ('printing.process.resource',
                 [('process_id.category', '=', 'printing')],
                 _('Add your presses and rates'),
                 _('Sheet limits, colours, speed and price of each machine.'),
                 'printing_core.action_printing_process_resource'),
                ('product.template', [('is_printing_material', '=', True)],
                 _('Add your papers and boards'),
                 _('One product per sheet size and grammage, with its rate.'),
                 'printing_core.action_printing_materials'),
                ('printing.product.family', [],
                 _('Define product families'),
                 _('Flyer, catalogue, box: they fill in a new specification.'),
                 'printing_core.action_printing_product_family'),
                ('printing.spec', [],
                 _('Describe the first job'),
                 _('Customer, size, paper, colours, finishing, quantities.'),
                 'printing_core.action_printing_spec'),
                ('printing.estimate', [],
                 _('Estimate and quote it'),
                 _('Confirming the quotation creates the print job.'),
                 'printing_estimation.action_printing_estimate')):
            steps.append({
                'title': title, 'help': help_text,
                'done': bool(self.env[model].search_count(domain, limit=1)),
                'action': {'xmlid': xmlid}})
        return {
            'title': _('Set up your print shop'),
            'intro': _('Five steps from an empty system to the first print '
                       'job.'),
            'done_label': _('Done'),
            'steps': steps,
        }


class MrpWorkorderShopFloor(models.Model):
    """Job identity on the operation: a press operator looks for the job on
    the ticket in hand, not for a manufacturing order reference."""
    _inherit = 'mrp.workorder'

    job_code = fields.Char(
        related='production_id.job_code', string='Job')
    job_title = fields.Char(
        related='production_id.job_title', string='Title')
    job_partner_id = fields.Many2one(
        related='production_id.job_partner_id', string='Customer')
    # Stored to sort and filter the operator's list by what is due first.
    job_deadline = fields.Datetime(
        related='production_id.date_deadline', string='Due Date', store=True)
    # The database sorts the state by its technical name, which puts finished
    # work before work that can start.
    job_state_rank = fields.Integer(
        compute='_compute_job_state_rank', store=True, aggregator=None,
        string='Status Order',
        help="Sorts running operations first, then the ones that can start, "
             "then the ones that wait.")
    job_spec_brief = fields.Text(
        related='production_id.job_spec_brief', string='Job Instructions')
    job_artwork_waiting = fields.Boolean(
        compute='_compute_job_waiting', string='Waiting For Artwork')
    job_waiting_for = fields.Char(
        compute='_compute_job_waiting', string='Waiting For',
        help="Why this operation cannot start yet.")

    @api.depends('state')
    def _compute_job_state_rank(self):
        for workorder in self:
            workorder.job_state_rank = WORKORDER_RANK.get(workorder.state, 0)

    @api.depends('state', 'production_id.state',
                 'production_id.artwork_required',
                 'production_id.artwork_approved',
                 'blocked_by_workorder_ids.state',
                 'blocked_by_workorder_ids.name')
    @api.depends_context('lang')
    def _compute_job_waiting(self):
        for workorder in self:
            waiting = (workorder.state not in ('done', 'cancel')
                       and workorder.production_id._job_artwork_waiting())
            previous = workorder.blocked_by_workorder_ids.filtered(
                lambda w: w.state not in ('done', 'cancel'))
            workorder.job_artwork_waiting = waiting
            workorder.job_waiting_for = (
                self.env._('artwork approval') if waiting
                else ", ".join(previous.mapped('name'))
                if workorder.state == 'blocked' else False)
