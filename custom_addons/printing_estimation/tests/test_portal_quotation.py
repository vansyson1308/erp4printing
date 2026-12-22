# Part of the Printing ERP Reference Product. License: LGPL-3.
"""What the customer sees of a quotation on the portal."""
from lxml import html

from odoo.tests import HttpCase, tagged

from .common import EstimateCase


@tagged('post_install', '-at_install', 'printing_flow')
class TestPortalQuotation(HttpCase, EstimateCase):

    def _page(self, order):
        self.env.flush_all()
        response = self.url_open(order.get_portal_url())
        self.assertEqual(response.status_code, 200)
        page = html.fromstring(response.content)
        self.assertTrue(page.xpath("//div[@id='portal_sale_content']"))
        return page

    def test_blocked_quotation_says_why_the_buttons_are_gone(self):
        estimate = self._computed_estimate()
        estimate.action_approve()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        order.require_signature = True
        order.action_quotation_sent()
        accept = "//a[@data-bs-target='#modalaccept']"
        notice = "//div[@id='printing_revision_notice']"
        page = self._page(order)
        self.assertTrue(page.xpath(accept))
        self.assertFalse(page.xpath(notice))

        self.spec.component_ids.colours_back = 0
        page = self._page(order)
        self.assertFalse(page.xpath(accept))
        self.assertEqual(len(page.xpath(notice)), 1)
        text = page.xpath(notice)[0].text_content()
        self.assertIn('is being revised', text)
        self.assertNotIn(estimate.name, text)

        # An accepted or cancelled order has nothing left to revise.
        order.action_cancel()
        self.assertFalse(self._page(order).xpath(notice))
