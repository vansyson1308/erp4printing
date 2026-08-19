# Part of the Printing ERP Reference Product. License: LGPL-3.
import logging

from odoo import fields, models

_logger = logging.getLogger('printing.events')


class PrintingExternalRefMixin(models.AbstractModel):
    """Pragmatic external-integration identifiers for key business records.

    Applied only to records where external integration is plausible
    (specification, estimate, job). Not a sync engine — just stable hooks.
    """
    _name = 'printing.external.ref.mixin'
    _description = 'Printing External Reference Mixin'

    external_system = fields.Char(
        help="Identifier of the external system owning or mirroring this record.")
    external_reference = fields.Char(
        help="Primary key or reference of this record in the external system.")
    sync_state = fields.Selection([
        ('none', 'Not Synced'),
        ('pending', 'Pending'),
        ('synced', 'Synced'),
        ('error', 'Error'),
    ], default='none')
    last_sync_at = fields.Datetime()


class PrintingEventMixin(models.AbstractModel):
    """Lightweight domain-event hook.

    ``_fire_printing_event`` is the single integration seam for lifecycle
    events (see docs/INTEGRATIONS.md). The base implementation logs and posts
    a tracking message; integrations override or subscribe via standard Odoo
    automation rules (base_automation) on the models' state fields.
    """
    _name = 'printing.event.mixin'
    _description = 'Printing Event Mixin'

    def _fire_printing_event(self, event_name, payload=None):
        for record in self:
            _logger.info("printing event %s :: %s(%s) %s",
                         event_name, record._name, record.id, payload or {})
            if hasattr(record, 'message_post'):
                record.message_post(body=self.env._(
                    "Event: %(event)s", event=event_name))
