# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Customer-portal language consistency.

Tokenized quotation pages are viewed by anonymous visitors; without the
website module there is no language negotiation, so pages fell back to
the database default regardless of the customer's language. The
quotation PDF already renders in the document partner's language — this
makes the portal page match it (§ client-facing UX: one coherent
language per customer across portal + PDF)."""
from odoo import http
from odoo.addons.sale.controllers.portal import CustomerPortal
from odoo.http import request


class PrentiqCustomerPortal(CustomerPortal):

    @http.route()
    def portal_order_page(self, order_id, *args, **kwargs):
        order = request.env['sale.order'].sudo().browse(int(order_id))
        # Only the language is read here; document access control stays
        # entirely with the standard super() implementation.
        lang = order.exists() and order.partner_id.lang
        if lang and lang in [
                code for code, _name in
                request.env['res.lang'].sudo().get_installed()]:
            request.update_context(lang=lang)
        return super().portal_order_page(order_id, *args, **kwargs)
