# Part of the Printing ERP Reference Product. License: LGPL-3.
import logging

from odoo import api, fields, models
from odoo.exceptions import UserError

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
                record.message_post(body=self._printing_event_text(
                    event_name, payload or {}))

    def _printing_event_text(self, event_name, payload):
        """Sentence for the chatter. The addon that fires an event says it
        in words; an unknown one is shown by its technical name."""
        return self.env._("Event: %(event)s", event=event_name)


# Proof that a state change comes from _set_state(). An object in the context
# cannot be sent over RPC, whatever key a caller guesses.
_TRANSITION = object()


class PrintingLifecycleMixin(models.AbstractModel):
    """``state`` only moves along declared transitions, through methods.

    The buttons carry the checks and side effects of a lifecycle; a plain
    write (form, import, RPC) would skip them.
    """
    _name = 'printing.lifecycle.mixin'
    _description = 'Printing Lifecycle Mixin'

    # {current state: states it may move to}
    _state_transitions = {}

    def _set_state(self, state):
        # An ordinary write: tracking and automation rules see it.
        self.with_context(printing_transition=_TRANSITION).write(
            {'state': state})

    def _check_state_change(self, state):
        by_method = self.env.context.get('printing_transition') is _TRANSITION
        for record in self:
            if record.state == state:
                continue
            if (not by_method
                    or state not in self._state_transitions.get(
                        record.state, ())):
                labels = dict(self._fields['state']._description_selection(
                    self.env))
                raise UserError(self.env._(
                    "%(name)s cannot be set from %(current)s to %(target)s "
                    "this way. Use the action buttons of the record.",
                    name=record.display_name,
                    current=labels.get(record.state, record.state),
                    target=labels.get(state, state)))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if record.state != 'draft':
                raise UserError(self.env._(
                    "%(name)s must start as a draft.",
                    name=record.display_name))
        return records

    def write(self, vals):
        if 'state' in vals:
            self._check_state_change(vals['state'])
        return super().write(vals)
