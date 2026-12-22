# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import models

from ..engine import imposition


class PrintingProcessResource(models.Model):
    _inherit = 'printing.process.resource'

    def sheet_fits(self, width_mm, height_mm):
        """Whether a press sheet of the given size can run on this resource.
        Same rule as the engine: the sheet may be turned by 90°."""
        self.ensure_one()
        return imposition.orient_sheet(
            width_mm, height_mm,
            self.min_sheet_width_mm, self.min_sheet_height_mm,
            self.max_sheet_width_mm, self.max_sheet_height_mm) is not None
