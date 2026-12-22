# Part of the Printing ERP Reference Product. License: LGPL-3.
from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _get_upstream_documents_and_responsibles(self, visited):
        """Let salespeople cancel or reduce an order.

        To warn whoever supplies the goods, upstream looks up the purchase
        orders behind each delivery. It reads them with the rights of the
        user, so with purchase_stock installed nobody without a purchase or
        stock role can cancel any delivered product. Only this lookup is
        elevated; the documents are returned with the user's own rights.
        """
        documents = super(
            StockMove, self.sudo())._get_upstream_documents_and_responsibles(
                visited)
        if self.env.su:
            return documents
        return [tuple(record.with_env(self.env) for record in entry)
                for entry in documents]
