# Part of the Printing ERP Reference Product. License: LGPL-3.
"""The product in Vietnamese: one sample of every kind of term, loaded the
way a deployment loads them. That nothing is missing from the files is the job
of scripts/check_translations.py; that the files reach the records is tested
here."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged
from odoo.tools.translate import TranslationModuleReader, code_translations

from .common import PrintingProductionCommon

ADDONS = ['printing_core', 'printing_estimation', 'printing_production']


@tagged('post_install', '-at_install', 'printing_production')
class TestVietnamese(PrintingProductionCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['res.lang']._activate_lang('vi_VN')
        cls.env['ir.module.module']._load_module_terms(
            ADDONS, ['vi_VN'], overwrite=True)
        cls.vi = cls.env(context={**cls.env.context, 'lang': 'vi_VN'})

    def test_menus_and_actions(self):
        for xmlid, name in (
                ('printing_core.menu_printing_specs', 'Quy cách'),
                ('printing_estimation.menu_printing_estimates',
                 'Bảng tính giá'),
                ('printing_production.menu_printing_jobs', 'Lệnh sản xuất'),
                ('printing_production.action_printing_workorders',
                 'Công đoạn sản xuất')):
            self.assertEqual(self.vi.ref(xmlid).name, name)
        self.assertIn(
            'Tạo bảng tính giá',
            self.vi.ref('printing_estimation.action_printing_estimate').help)

    def test_fields_and_selections(self):
        labels = self.vi['printing.estimate.option'].fields_get(
            ['margin_pct', 'margin_on_price_pct', 'selection_state'])
        # Two figures that must never share a name.
        self.assertEqual(labels['margin_pct']['string'],
                         'Cộng thêm trên giá vốn (%)')
        self.assertEqual(labels['margin_on_price_pct']['string'],
                         'Biên lợi nhuận trên giá bán (%)')
        self.assertIn(('committed', 'Đã chốt'),
                      labels['selection_state']['selection'])

    def test_views(self):
        for model, xmlid, view_type, term in (
                ('printing.estimate',
                 'printing_estimation.printing_estimate_view_form', 'form',
                 'Tính phương án'),
                ('mrp.production',
                 'printing_production.printing_job_view_kanban', 'kanban',
                 'Chờ duyệt mẫu'),
                ('mrp.workorder',
                 'printing_production.printing_workorder_view_kanban',
                 'kanban', 'Bắt đầu')):
            arch = self.vi[model].get_view(
                self.vi.ref(xmlid).id, view_type)['arch']
            self.assertIn(term, arch)

    def test_every_record_term_is_translated(self):
        """Odoo's own export finds nothing left in English."""
        # Same word in both languages (mm, gsm, Prentiq).
        same = {'mm', 'gsm', 'ID', 'Lead', 'Prentiq', 'v'}
        left = []
        for (_module, kind, name, xmlid, source, value,
             _comments) in TranslationModuleReader(
                self.env.cr, modules=ADDONS, lang='vi_VN'):
            if kind == 'code' or value or source in same:
                continue
            if name.startswith('ir.model.fields,'):
                record = self.env.ref(xmlid)
                field = self.env[record.model]._fields[record.name]
                if field._module not in ADDONS:
                    continue  # belongs to whatever else is installed
            left.append((name, xmlid, source))
        self.assertFalse(left)

    def test_messages(self):
        estimate = self._quotation()[1].copy()
        with self.assertRaisesRegex(UserError, 'Hãy duyệt bảng tính giá'):
            estimate.with_env(self.vi).action_generate_quotation()

    def test_overview(self):
        manager = new_test_user(
            self.env, 'vi_manager',
            'base.group_user,printing_core.group_printing_manager')
        self._confirmed_job()
        data = self.vi['mrp.production'].with_user(
            manager).get_prentiq_overview_data()
        self.assertEqual(data['title'], 'Tổng quan xưởng in')
        self.assertEqual(data['attention_title'], 'Việc cần xử lý')
        self.assertIn('Lệnh trễ hạn', [kpi['label'] for kpi in data['kpis']])
        self.assertIn('Lợi nhuận thực tế tháng này',
                      [kpi['label'] for kpi in data['money_kpis']])
        self.assertIn('Chờ duyệt mẫu',
                      [group['title'] for group in data['attention']])

    def test_quotation(self):
        """What the customer reads: the order line and the options table."""
        self.partner.lang = 'vi_VN'
        spec = self._quotation()[0].copy()
        spec.quantity_ids = [Command.create({'quantity': 10000})]
        estimate = self.env['printing.estimate'].create({'spec_id': spec.id})
        estimate.action_compute()
        estimate.action_approve()
        estimate.action_generate_quotation()
        order = estimate.sale_order_id
        self.assertIn('Màu in: 4/4', order.order_line.name)
        self.assertIn('Số lượng: 5.000', order.order_line.name)
        content = self.env['ir.actions.report']._render_qweb_html(
            'sale.report_saleorder', order.ids)[0].decode()
        for text in ('Phương án số lượng', 'Quý khách tham khảo',
                     'Đơn giá', 'Đã chọn'):
            self.assertIn(text, content)
        self.assertNotIn('Quantity Options', content)

    def test_client_side(self):
        messages = {
            term['id']: term['string']
            for term in code_translations.get_web_translations(
                'printing_production', 'vi_VN')['messages']}
        self.assertEqual(messages['Refresh'], 'Làm mới')
        self.assertIn('Không tải được số liệu', messages[
            'The figures could not be loaded. Check the connection and try '
            'again.'])

    def test_stored_texts_speak_the_language_of_their_reader(self):
        """Texts that used to be written in English or as technical codes."""
        self.vendor.lang = 'vi_VN'
        _spec, estimate, order = self._quotation(with_foil=True)
        self.assertIn(
            'Estimate approved.',
            ' '.join(estimate.message_ids.mapped('body')))
        order.with_env(self.vi).action_confirm()
        job = self._live_job(estimate)
        # The vendor's purchase order, without our notes on the price.
        self.assertIn('(5.000 sản phẩm)', job.outsource_po_line_ids.name)
        self.assertNotIn('canh máy', job.outsource_po_line_ids.name)
        self.assertIn(
            f'Đã tạo lệnh sản xuất {job.job_code}.',
            ' '.join(estimate.message_ids.mapped('body')))
        # Decimal comma, on screen and on paper.
        self.assertRegex(job.with_env(self.vi).cost_variance_label,
                         r'^Chưa hoàn thành — chi phí đến nay thấp hơn '
                         r'kế hoạch \d+,\d%$')
        self.assertRegex(job.cost_variance_label,
                         r'^Not completed — costs so far are \d+\.\d% under '
                         r'plan$')

    def test_machines_are_named_in_the_readers_language(self):
        self.p_print.with_env(self.vi).name = 'In thử'
        resource = self.p_print.resource_ids
        self.assertEqual(resource.with_env(self.vi).display_name,
                         'In thử @ Prod Press')
        self.assertEqual(resource.with_env(
            self.env(context={**self.env.context, 'lang': 'en_US'})
        ).display_name, 'Prod Offset @ Prod Press')
