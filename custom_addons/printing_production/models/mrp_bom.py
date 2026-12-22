# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import api, fields, models
from odoo.exceptions import UserError

# Value of the ``printing_generator`` context key that unlocks snapshots.
# Context is client-controlled over RPC, so a plain ``True`` could be sent by
# anyone; the identity of this object cannot be expressed in JSON or XML-RPC.
SNAPSHOT_GENERATOR = object()

# Structural fields of a snapshot BoM that must not change after generation.
SNAPSHOT_PROTECTED_FIELDS = {
    'bom_line_ids', 'operation_ids', 'byproduct_ids', 'product_tmpl_id',
    'product_id', 'product_qty', 'product_uom_id', 'type', 'consumption',
    'allow_operation_dependencies',
    # Clearing the flag would switch every guard below off.
    'is_printing_snapshot', 'printing_estimate_option_id',
}


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    # copy=False: a duplicated snapshot is an ordinary, editable BoM.
    is_printing_snapshot = fields.Boolean(
        readonly=True, copy=False,
        help="Generated production snapshot of a committed estimate option. "
             "Represents the assumptions committed at job release time and "
             "must not silently change afterwards.")
    printing_estimate_option_id = fields.Many2one(
        'printing.estimate.option', readonly=True, copy=False,
        index='btree_not_null')

    def _is_snapshot_generator(self):
        return (self.env.context.get('printing_generator')
                is SNAPSHOT_GENERATOR)

    def write(self, vals):
        if (set(vals) & SNAPSHOT_PROTECTED_FIELDS
                and not self._is_snapshot_generator()):
            for bom in self.filtered('is_printing_snapshot'):
                raise UserError(self.env._(
                    "%(bom)s is a committed production snapshot and cannot "
                    "be modified. Re-estimate and create a new job for "
                    "changed requirements.", bom=bom.display_name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_printing_snapshot(self):
        for bom in self.filtered('is_printing_snapshot'):
            raise UserError(self.env._(
                "%(bom)s is a committed production snapshot and cannot be "
                "deleted.", bom=bom.display_name))


class MrpRoutingWorkcenter(models.Model):
    _inherit = 'mrp.routing.workcenter'

    printing_process_id = fields.Many2one(
        'printing.process', readonly=True,
        help="Semantic process snapshot — lets job costing split machine "
             "vs finishing time without name matching.")


class PrintingSnapshotLineGuard(models.AbstractModel):
    """Shared guard: structural rows of a snapshot BoM are immutable."""
    _name = 'printing.snapshot.line.guard'
    _description = 'Printing Snapshot Line Guard'

    def _check_snapshot_guard(self):
        if self.env['mrp.bom']._is_snapshot_generator():
            return
        for record in self:
            if record.bom_id.is_printing_snapshot:
                raise UserError(self.env._(
                    "%(bom)s is a committed production snapshot; its "
                    "components and operations cannot be modified.",
                    bom=record.bom_id.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._check_snapshot_guard()
        return records

    def write(self, vals):
        self._check_snapshot_guard()
        result = super().write(vals)
        if 'bom_id' in vals:  # a row moved INTO a snapshot
            self._check_snapshot_guard()
        return result

    def unlink(self):
        self._check_snapshot_guard()
        return super().unlink()


class MrpBomLine(models.Model):
    _name = 'mrp.bom.line'
    _inherit = ['mrp.bom.line', 'printing.snapshot.line.guard']


class MrpRoutingWorkcenterGuard(models.Model):
    _name = 'mrp.routing.workcenter'
    _inherit = ['mrp.routing.workcenter', 'printing.snapshot.line.guard']


class MrpBomByproduct(models.Model):
    _name = 'mrp.bom.byproduct'
    _inherit = ['mrp.bom.byproduct', 'printing.snapshot.line.guard']
