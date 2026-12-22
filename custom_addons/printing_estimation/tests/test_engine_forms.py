# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Pure engine tests: press forms, sheet orientation, finishing scope,
price breaks and structured messages."""
import json
from dataclasses import replace

from odoo.addons.printing_estimation.engine import (
    imposition, inputs, messages, pipeline,
)
from odoo.addons.printing_estimation.engine.inputs import (
    ComponentInput, EngineConfig, FinishingInput, SpecInput,
)
from odoo.addons.printing_estimation.tests.test_engine import (
    _material, _press, _support,
)
from odoo.tests import BaseCase as TestCase, tagged

FORMS = EngineConfig(count_forms=True)
NO_FORMS = EngineConfig(count_forms=False)


def _cover():
    return ComponentInput(
        role='cover', colours_front=4, colours_back=4,
        material=_material(product_id=2, name='Cover 250gsm',
                           unit_cost=3600.0))


def _body(**material):
    return ComponentInput(role='body', material=_material(**material),
                          colours_front=4, colours_back=4)


def _catalogue(pages=32, quantity=2000, components=None, finishing=()):
    return SpecInput(
        finished_width_mm=210, finished_height_mm=297, bleed_mm=3,
        pages=pages, has_pages=True,
        components=components or (_cover(), _body()),
        finishing=tuple(finishing), quantities=(quantity,))


def _flyer(quantity=10000, finishing=(), **material):
    return SpecInput(
        finished_width_mm=148, finished_height_mm=210, bleed_mm=3,
        pages=0, has_pages=False, components=(_body(**material),),
        finishing=tuple(finishing), quantities=(quantity,))


def _one(spec, press=None, support=None, config=NO_FORMS):
    options, skipped = pipeline.compute_options(
        spec, [press or _press()], support or _support(), config)
    assert len(options) == 1, skipped
    return options[0], skipped


def _lines(option, section):
    return [line for line in option.lines if line.section == section]


@tagged('standard', 'at_install', 'printing_engine')
class TestPressForms(TestCase):

    def test_form_count(self):
        # 8-up, both sides: 16 pages per form.
        self.assertEqual(imposition.forms_for_paged(32, 8), 2)
        self.assertEqual(imposition.forms_for_paged(16, 8), 1)
        self.assertEqual(imposition.forms_for_paged(36, 8), 3)
        self.assertEqual(imposition.forms_for_paged(8, 8), 1)

    def test_partial_last_form_is_repeated(self):
        # 32 pages: two full forms, one sheet of each per copy.
        self.assertEqual(imposition.sheets_for_forms(1000, 32, 8), 2000)
        # 36 pages: the last 4 pages stand 4 times on their sheet.
        self.assertEqual(imposition.sheets_for_forms(1000, 36, 8), 2250)
        # 28 pages: 12 pages stand once on 16 places; 4 places stay blank.
        self.assertEqual(imposition.sheets_for_forms(1000, 28, 8), 2000)
        # A booklet smaller than one form is repeated too.
        self.assertEqual(imposition.sheets_for_forms(1000, 8, 8), 500)

    def test_catalogue_plates_and_make_ready_per_form(self):
        """32 pages 8-up are two body forms plus the cover form."""
        option, _skipped = _one(_catalogue(), config=FORMS)
        cover, body = option.trace['components']
        self.assertEqual((cover['forms'], body['forms']), (1, 2))
        self.assertEqual((cover['plates'], body['plates']), (8, 16))
        self.assertEqual(option.trace['press_setups'], 3)
        # Make-ready sheets: 150 per form. Body 4000 net + 80 run + 300.
        self.assertEqual(body['total_sheets'], 4380)
        self.assertEqual(cover['total_sheets'], 500 + 10 + 150)
        printing = _lines(option, 'printing')[0]
        impressions = (4380 + 660) * 2
        self.assertAlmostEqual(
            printing.amount, 3 * 350000 + impressions / 1000 * 180000)
        self.assertAlmostEqual(
            printing.duration_min, 3 * 45 + impressions / 8000 * 60)

    def test_policy_off_keeps_the_former_figures(self):
        option, _skipped = _one(_catalogue(), config=NO_FORMS)
        self.assertEqual(option.trace['total_plates'], 16)
        self.assertEqual(option.trace['press_setups'], 1)
        self.assertEqual(option.trace['components'][1]['total_sheets'], 4230)
        self.assertFalse(option.trace['count_forms'])
        self.assertFalse(EngineConfig().count_forms)

    def test_single_form_work_costs_the_same_under_both_policies(self):
        off, _skipped = _one(_flyer(), config=NO_FORMS)
        on, _skipped = _one(_flyer(), config=FORMS)
        self.assertEqual(on.planned_cost, off.planned_cost)

    def test_plateless_route_is_not_charged_per_form(self):
        """A digital press prints the pages of a book in one go."""
        digital = _press(requires_plates=False, is_perfecting=True,
                         run_rate_basis='per_click', run_rate_value=1800,
                         waste_setup_sheets=10)
        for pages in (28, 32):
            spec = _catalogue(pages=pages)
            off, _skipped = _one(spec, digital, config=NO_FORMS)
            on, _skipped = _one(spec, digital, config=FORMS)
            self.assertEqual(on.planned_cost, off.planned_cost)
            self.assertEqual(on.trace['press_setups'], 1)
            self.assertEqual(on.trace['total_plates'], 0)

    def test_unprinted_component_is_no_form(self):
        """A blank insert passes no plates: no setup, no make-ready."""
        insert = replace(_body(product_id=3), role='insert',
                         colours_front=0, colours_back=0)
        spec = _catalogue(components=(_cover(), _body(), insert))
        option, _skipped = _one(spec, config=FORMS)
        blank = option.trace['components'][2]
        self.assertEqual((blank['forms'], blank['plates']), (0, 0))
        self.assertEqual(option.trace['press_setups'], 3)
        # 2,000 leaves 8-up + 2% running waste, without 150 for a form.
        self.assertEqual(blank['total_sheets'], 250 + 5)
        # One colour on one side is a form again.
        printed = replace(insert, colours_front=1)
        option, _skipped = _one(
            replace(spec, components=(_cover(), _body(), printed)),
            config=FORMS)
        self.assertEqual(option.trace['press_setups'], 4)
        # The former arithmetic does not move.
        option, _skipped = _one(spec, config=NO_FORMS)
        self.assertEqual(option.trace['press_setups'], 1)
        self.assertEqual(
            option.trace['components'][2]['total_sheets'], 250 + 5 + 150)

    def test_job_without_any_colour_mentions_no_setup(self):
        blank = replace(_body(), colours_front=0, colours_back=0)
        option, _skipped = _one(_flyer(), config=FORMS)
        blank_option, _skipped = _one(
            replace(_flyer(), components=(blank,)), config=FORMS)
        for result, codes in ((option, ['work_line', 'note_setup']),
                              (blank_option, ['work_line', 'note_minimum'])):
            line = _lines(result, 'printing')[0]
            self.assertEqual([part['code'] for part in line.messages], codes)

    def test_per_hour_press_pays_each_setup(self):
        press = _press(run_rate_basis='per_hour', run_rate_value=600000,
                       setup_cost=0, min_charge=0)
        option, _skipped = _one(_catalogue(), press, config=FORMS)
        hours = 3 * 45 / 60 + (4380 + 660) * 2 / 8000
        self.assertAlmostEqual(
            _lines(option, 'printing')[0].amount, hours * 600000)


@tagged('standard', 'at_install', 'printing_engine')
class TestSheetOrientation(TestCase):

    def test_orient_sheet(self):
        limits = dict(min_width=360, min_height=520,
                      max_width=720, max_height=1020)
        self.assertEqual(
            imposition.orient_sheet(650, 920, **limits), (650, 920))
        self.assertEqual(
            imposition.orient_sheet(920, 650, **limits), (650, 920))
        self.assertIsNone(imposition.orient_sheet(1030, 650, **limits))
        # SRA3 stays too small for the B1 press either way round.
        self.assertIsNone(imposition.orient_sheet(320, 450, **limits))
        self.assertEqual(imposition.orient_sheet(320, 450), (320, 450))

    def test_press_card_written_the_other_way_round(self):
        turned = _press(min_sheet_width_mm=520, min_sheet_height_mm=360,
                        max_sheet_width_mm=1020, max_sheet_height_mm=720)
        option, skipped = _one(_flyer(), turned)
        self.assertEqual(skipped, [])
        self.assertEqual(option.trace['components'][0]['ups'], 16)

    def test_demo_digital_press_still_excludes_the_large_sheet(self):
        digital = _press(min_sheet_width_mm=0, min_sheet_height_mm=0,
                         max_sheet_width_mm=330, max_sheet_height_mm=488)
        options, skipped = pipeline.compute_options(
            _flyer(), [digital], _support(), NO_FORMS)
        self.assertEqual(options, [])
        self.assertIn('sheet-size range', skipped[0]['reason'])


@tagged('standard', 'at_install', 'printing_engine')
class TestFinishingScope(TestCase):

    def test_cover_only_without_cover_is_not_charged(self):
        for basis in ('finished_unit', 'fixed', 'press_sheet', 'impression'):
            support = _support()
            support['FOIL'] = replace(support['FOIL'], quantity_basis=basis)
            option, _skipped = _one(
                _flyer(finishing=[FinishingInput('FOIL', 'cover_only')]),
                support=support)
            self.assertFalse(_lines(option, 'outsource'), basis)

    def test_impression_basis_follows_apply_to(self):
        support = _support()
        support['CUT'] = replace(support['CUT'], quantity_basis='impression')
        option, _skipped = _one(
            _catalogue(finishing=[FinishingInput('CUT', 'cover_only')]),
            support=support)
        self.assertEqual(_lines(option, 'finishing')[0].quantity,
                         option.trace['components'][0]['impressions'])

    def test_machine_too_small_falls_back_and_says_so(self):
        small = replace(_support()['CUT'], id=31, name='Cut @ Small',
                        max_sheet_width_mm=520, max_sheet_height_mm=720)
        large = replace(_support()['CUT'], id=32, name='Cut @ Large')
        support = {**_support(), 'CUT': (small, large)}
        option, skipped = _one(
            _flyer(finishing=[FinishingInput('CUT')]), support=support)
        self.assertEqual(_lines(option, 'finishing')[0].resource_id, 32)
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]['resource'], 'Cut @ Small')
        self.assertIn('Cut @ Large is used instead', skipped[0]['reason'])

    def test_passed_over_machine_is_listed_once_per_quantity(self):
        small = replace(_support()['CUT'], id=31, name='Cut @ Small',
                        max_sheet_width_mm=520, max_sheet_height_mm=720)
        support = {**_support(), 'CUT': (small, _support()['CUT'])}
        options, skipped = pipeline.compute_options(
            _flyer(finishing=[FinishingInput('CUT')]),
            [_press(), _press(id=11, name='Offset @ Two')], support, NO_FORMS)
        self.assertEqual(len(options), 2)
        self.assertEqual(len(skipped), 1)

    def test_no_capable_machine_excludes_the_route(self):
        small = replace(_support()['CUT'], max_sheet_width_mm=520,
                        max_sheet_height_mm=720)
        options, skipped = pipeline.compute_options(
            _flyer(finishing=[FinishingInput('CUT')]), [_press()],
            {**_support(), 'CUT': small}, NO_FORMS)
        self.assertEqual(options, [])
        self.assertIn('can take the 650 × 920 mm sheet',
                      skipped[0]['reason'])

    def test_sheet_limits_do_not_bind_work_on_finished_units(self):
        support = _support()
        support['PACK'] = replace(support['PACK'], max_sheet_width_mm=300,
                                  max_sheet_height_mm=400)
        option, skipped = _one(
            _flyer(finishing=[FinishingInput('PACK')]), support=support)
        self.assertTrue(_lines(option, 'packing'))
        self.assertEqual(skipped, [])


@tagged('standard', 'at_install', 'printing_engine')
class TestMaterialPriceBreaks(TestCase):

    BREAKS = ((0, 2500.0, 'supplier:A'), (1000, 2000.0, 'supplier:B'))

    def test_break_follows_the_sheets_bought(self):
        for quantity, rate, source in ((1000, 2500.0, 'supplier:A'),
                                       (20000, 2000.0, 'supplier:B')):
            option, _skipped = _one(
                _flyer(quantity=quantity, price_breaks=self.BREAKS))
            line = _lines(option, 'material')[0]
            self.assertEqual((line.rate, line.rate_source), (rate, source))
            self.assertAlmostEqual(line.amount, line.quantity * rate)

    def test_same_paper_in_two_components_is_bought_together(self):
        body = _body(price_breaks=((0, 2500.0, 'a'), (4500, 2000.0, 'b')))
        option, _skipped = _one(_catalogue(
            components=(replace(body, role='cover'), body)))
        cover, text = _lines(option, 'material')
        self.assertLess(text.quantity, 4500)
        self.assertEqual((cover.rate, text.rate), (2000.0, 2000.0))


@tagged('standard', 'at_install', 'printing_engine')
class TestMessages(TestCase):

    def test_amount_can_be_reconciled_from_the_line(self):
        option, _skipped = _one(_flyer(quantity=100))
        printing = _lines(option, 'printing')[0]
        codes = [part['code'] for part in printing.messages]
        self.assertEqual(codes, ['work_line', 'note_setup', 'note_minimum'])
        calculated = printing.messages[2]['params']['calculated']
        self.assertAlmostEqual(
            calculated, 350000 + printing.quantity * printing.rate / 1000)
        self.assertLess(calculated, printing.amount)
        option, _skipped = _one(_catalogue(), config=FORMS)
        note = _lines(option, 'printing')[0].messages[1]
        self.assertEqual(messages.render(note), 'incl. 3 setups × 350,000')

    def test_large_quantities_are_written_out(self):
        text = messages.render(messages.message(
            'work_line', process='P', resource='R', quantity=1234567,
            uom=messages.message('uom_impressions')))
        self.assertEqual(text, 'P — R (1,234,567 impressions)')

    def test_translation_reaches_nested_messages(self):
        words = {'cover': 'bìa'}
        msg = messages.message(
            'piece_does_not_fit', role=messages.message('role_cover'),
            piece='1 × 1', sheet='2 × 2')
        text = messages.render(msg, translate=lambda s: words.get(s, s))
        self.assertIn('The bìa piece', text)

    def test_unknown_code_renders_empty(self):
        self.assertEqual(messages.render({'code': 'gone', 'params': {}}), '')

    def test_every_template_formats(self):
        class Any(dict):
            def __missing__(self, key):
                return 'x'
        for code, template in messages.TEMPLATES.items():
            self.assertTrue(template % Any(), code)

    def test_output_is_json_serializable(self):
        options, skipped = pipeline.compute_options(
            _catalogue(finishing=[FinishingInput('CUT')]),
            [_press(), _press(max_colours=2)], _support(), FORMS)
        self.assertEqual(json.loads(json.dumps(skipped)), skipped)
        json.dumps(options[0].trace)


@tagged('standard', 'at_install', 'printing_engine')
class TestFingerprint(TestCase):

    def test_detects_a_change_only_with_proof(self):
        before = inputs.fingerprint({'pages': 32, 'margin_pct': 30.0})
        same = inputs.fingerprint({'margin_pct': 30.0, 'pages': 32})
        after = inputs.fingerprint({'pages': 36, 'margin_pct': 30.0})
        self.assertEqual(before, same)
        self.assertTrue(inputs.fingerprint_differs(before, after))
        self.assertFalse(inputs.fingerprint_differs(before, same))
        self.assertFalse(inputs.fingerprint_differs(False, after))
        self.assertFalse(inputs.fingerprint_differs('v0:abc', after))
