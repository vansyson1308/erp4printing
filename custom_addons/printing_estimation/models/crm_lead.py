# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    # The groups keep opportunities readable for salespeople who have no
    # printing role.
    printing_spec_ids = fields.One2many(
        'printing.spec', 'lead_id',
        groups='printing_core.group_printing_user')
    printing_spec_count = fields.Integer(
        compute='_compute_printing_spec_count',
        groups='printing_core.group_printing_user')

    @api.depends('printing_spec_ids')
    def _compute_printing_spec_count(self):
        for lead in self:
            lead.printing_spec_count = len(lead.printing_spec_ids)

    def action_new_printing_spec(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Printing Specification'),
            'res_model': 'printing.spec',
            'view_mode': 'form',
            'context': {
                'default_lead_id': self.id,
                'default_partner_id': self.partner_id.id,
                'default_title': self.name,
            },
        }

    def action_view_printing_specs(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Specifications'),
            'res_model': 'printing.spec',
            'view_mode': 'list,form',
            'domain': [('lead_id', '=', self.id)],
        }


class PrintingSpec(models.Model):
    _inherit = 'printing.spec'

    lead_id = fields.Many2one('crm.lead', string='RFQ / Opportunity',
                              copy=False, index='btree_not_null')
    estimate_ids = fields.One2many(
        'printing.estimate', 'spec_id',
        groups='printing_core.group_printing_estimator')
    estimate_count = fields.Integer(
        compute='_compute_estimate_count',
        groups='printing_core.group_printing_estimator')

    @api.depends('estimate_ids')
    def _compute_estimate_count(self):
        for spec in self:
            spec.estimate_count = len(spec.estimate_ids)

    def action_new_estimate(self):
        self.ensure_one()
        if self.state == 'draft':
            self.action_mark_complete()
        # The specification's company prices it: its machines, its policies.
        estimate = self.env['printing.estimate'].with_company(
            self.company_id or self.env.company).create({'spec_id': self.id})
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'printing.estimate',
            'res_id': estimate.id,
            'view_mode': 'form',
        }

    def action_view_estimates(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Estimates'),
            'res_model': 'printing.estimate',
            'view_mode': 'list,form',
            'domain': [('spec_id', '=', self.id)],
        }
