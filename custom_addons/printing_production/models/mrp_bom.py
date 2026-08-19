# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import fields, models
from odoo.exceptions import UserError

# Structural fields of a snapshot BoM that must not change after generation.
SNAPSHOT_PROTECTED_FIELDS = {
    'bom_line_ids', 'operation_ids', 'byproduct_ids', 'product_tmpl_id',
    'product_id', 'product_qty', 'type', 'consumption',
}


class MrpBom(models.Model):
    _inherit = 'mrp.bom'

    is_printing_snapshot = fields.Boolean(
        readonly=True,
        help="Generated production snapshot of a committed estimate option. "
             "Represents the assumptions committed at job release time and "
             "must not silently change afterwards.")
    printing_estimate_option_id = fields.Many2one(
        'printing.estimate.option', readonly=True, index='btree_not_null')

    def write(self, vals):
        if (set(vals) & SNAPSHOT_PROTECTED_FIELDS
                and not self.env.context.get('printing_generator')):
            for bom in self.filtered('is_printing_snapshot'):
                raise UserError(self.env._(
                    "%(bom)s is a committed production snapshot and cannot "
                    "be modified. Re-estimate and create a new job for "
                    "changed requirements.", bom=bom.display_name))
        return super().write(vals)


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
        if self.env.context.get('printing_generator'):
            return
        for record in self:
            if record.bom_id.is_printing_snapshot:
                raise UserError(self.env._(
                    "%(bom)s is a committed production snapshot; its "
                    "components and operations cannot be modified.",
                    bom=record.bom_id.display_name))

    def write(self, vals):
        self._check_snapshot_guard()
        return super().write(vals)

    def unlink(self):
        self._check_snapshot_guard()
        return super().unlink()


class MrpBomLine(models.Model):
    _name = 'mrp.bom.line'
    _inherit = ['mrp.bom.line', 'printing.snapshot.line.guard']


class MrpRoutingWorkcenterGuard(models.Model):
    _name = 'mrp.routing.workcenter'
    _inherit = ['mrp.routing.workcenter', 'printing.snapshot.line.guard']
