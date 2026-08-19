# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Pure engine tests — no database. Reference golden values.

These golden numbers validate the DETERMINISM and arithmetic of the
reference policies with synthetic demo rates. They deliberately do NOT
claim to validate any client's pricing (see docs/ESTIMATION_ENGINE.md for
how client historical quotes become golden fixtures later).
"""
from odoo.addons.printing_estimation.engine import imposition, pipeline
from odoo.addons.printing_estimation.engine.inputs import (
    ComponentInput, EngineConfig, FinishingInput, MaterialInput,
    ResourceInput, SpecInput,
)
from odoo.tests import BaseCase as TestCase, tagged


def _material(**kw):
    values = dict(product_id=1, name='Paper 150gsm 650x920',
                  sheet_width_mm=650, sheet_height_mm=920,
                  unit_cost=2000.0, cost_source='estimating_rate')
    values.update(kw)
    return MaterialInput(**values)


def _press(**kw):
    values = dict(
        id=10, name='Offset @ Press', process_code='OFFSET',
        process_name='Offset Print', process_category='printing',
        quantity_basis='impression', resource_type='workcenter',
        setup_time_min=45, setup_cost=350000, run_rate_basis='per_1000_impressions',
        run_rate_value=180000, run_speed_per_hour=8000, min_charge=500000,
        max_sheet_width_mm=720, max_sheet_height_mm=1020,
        min_sheet_width_mm=360, min_sheet_height_mm=520,
        max_colours=4, requires_plates=True,
        waste_setup_sheets=150, waste_run_pct=2.0,
        is_perfecting=False, workcenter_id=1)
    values.update(kw)
    return ResourceInput(**values)


def _support():
    plate = ResourceInput(
        id=20, name='Plate @ CTP', process_code='PLATE',
        process_name='Plate Making', process_category='prepress',
        quantity_basis='plate', resource_type='workcenter',
        run_rate_basis='per_unit', run_rate_value=140000,
        run_speed_per_hour=12, workcenter_id=2)
    cut = ResourceInput(
        id=21, name='Cut @ Guillotine', process_code='CUT',
        process_name='Cut', process_category='finishing',
        quantity_basis='press_sheet', resource_type='workcenter',
        setup_cost=50000, run_rate_basis='per_sheet', run_rate_value=30,
        run_speed_per_hour=5000, workcenter_id=3)
    pack = ResourceInput(
        id=22, name='Pack @ Station', process_code='PACK',
        process_name='Pack', process_category='packing',
        quantity_basis='finished_unit', resource_type='workcenter',
        run_rate_basis='per_unit', run_rate_value=60,
        run_speed_per_hour=3000, workcenter_id=4)
    foil = ResourceInput(
        id=23, name='Foil @ Vendor', process_code='FOIL',
        process_name='Foil Stamping', process_category='finishing',
        quantity_basis='finished_unit', resource_type='vendor',
        setup_cost=400000, run_rate_basis='per_unit', run_rate_value=900,
        min_charge=600000, vendor_id=7, service_product_id=8)
    return {'PLATE': plate, 'CUT': cut, 'PACK': pack, 'FOIL': foil}


@tagged('standard', 'at_install', 'printing_engine')
class TestImposition(TestCase):

    def test_n_up_flat(self):
        # A5 flyer (148x210 + 3 bleed) on 650x920 with 12 gripper:
        # 4 × 4 portrait pieces (616 × 864 in 650 × 908 usable) = 16-up.
        self.assertEqual(imposition.n_up(148, 210, 650, 920, 3, 12), 16)

    def test_n_up_orientation(self):
        # A landscape-only fit must be found by trying both orientations.
        self.assertEqual(imposition.n_up(300, 100, 320, 620, 0, 0), 6)

    def test_n_up_no_fit(self):
        self.assertEqual(imposition.n_up(700, 1000, 650, 920, 3, 12), 0)

    def test_sheets_paged(self):
        # 32 pages, 8 pages per side -> 16 pages/sheet -> 2 sheets per copy
        self.assertEqual(imposition.sheets_for_paged(1000, 32, 8), 2000)

    def test_apply_waste(self):
        self.assertEqual(imposition.apply_waste(1000, 150, 2.0), 1170)


@tagged('standard', 'at_install', 'printing_engine')
class TestPipelineGolden(TestCase):
    """Golden reference case: A5 flyer, 4/4, 10k on the offset route."""

    def _spec(self, quantities=(10000,)):
        return SpecInput(
            finished_width_mm=148, finished_height_mm=210, bleed_mm=3,
            pages=0, has_pages=False,
            components=(ComponentInput(
                role='body', material=_material(),
                colours_front=4, colours_back=4),),
            finishing=(FinishingInput('CUT'), FinishingInput('PACK')),
            quantities=quantities,
        )

    def test_flyer_offset_golden(self):
        options, skipped = pipeline.compute_options(
            self._spec(), [_press()], _support(),
            EngineConfig(margin_pct=30, overhead_pct=8))
        self.assertEqual(skipped, [])
        self.assertEqual(len(options), 1)
        option = options[0]
        # 16-up -> 625 net sheets; +2% run waste (13) + 150 setup = 788 sheets
        trace = option.trace['components'][0]
        self.assertEqual(trace['ups'], 16)
        self.assertEqual(trace['net_sheets'], 625)
        self.assertEqual(trace['total_sheets'], 788)
        # duplex non-perfecting -> 2 passes -> 1576 impressions, 8 plates
        self.assertEqual(trace['impressions'], 1576)
        self.assertEqual(option.trace['total_plates'], 8)
        by_section = {}
        for line in option.lines:
            by_section.setdefault(line.section, 0.0)
            by_section[line.section] += line.amount
        self.assertAlmostEqual(by_section['material'], 788 * 2000.0)
        self.assertAlmostEqual(by_section['prepress'], 8 * 140000.0)
        # printing: setup 350000 + 1576/1000*180000 = 633680 (> min charge)
        self.assertAlmostEqual(by_section['printing'], 633680.0)
        # cut: 50000 + 788*30 = 73640 ; pack: 10000*60 = 600000
        self.assertAlmostEqual(by_section['finishing'], 73640.0)
        self.assertAlmostEqual(by_section['packing'], 600000.0)
        subtotal = 788 * 2000.0 + 1120000.0 + 633680.0 + 73640.0 + 600000.0
        self.assertAlmostEqual(by_section['overhead'], subtotal * 0.08)
        self.assertAlmostEqual(option.planned_cost, subtotal * 1.08)
        self.assertAlmostEqual(
            option.price_unit, option.planned_cost / 10000 * 1.30)

    def test_determinism(self):
        run1, _ = pipeline.compute_options(
            self._spec(), [_press()], _support(), EngineConfig())
        run2, _ = pipeline.compute_options(
            self._spec(), [_press()], _support(), EngineConfig())
        self.assertEqual(run1[0].trace, run2[0].trace)
        self.assertEqual(run1[0].planned_cost, run2[0].planned_cost)

    def test_min_charge_floor(self):
        options, _ = pipeline.compute_options(
            self._spec(quantities=(100,)), [_press()], _support(),
            EngineConfig())
        printing = [line for line in options[0].lines
                    if line.section == 'printing'][0]
        self.assertEqual(printing.amount, 500000.0,
                         "small runs must hit the press minimum charge")

    def test_route_not_feasible_reports_reason(self):
        small_press = _press(max_sheet_width_mm=320, max_sheet_height_mm=450,
                             name='Digital @ Small')
        options, skipped = pipeline.compute_options(
            self._spec(), [small_press], _support(), EngineConfig())
        self.assertEqual(options, [])
        self.assertEqual(len(skipped), 1)
        entry = skipped[0]
        self.assertEqual(entry['resource'], 'Digital @ Small')
        self.assertEqual(entry['quantity'], 10000)
        self.assertIn('sheet-size range', entry['reason'])
        # Configured bounds are quoted from real configuration data.
        self.assertIn('up to 320 × 450 mm', entry['reason'])

    def test_vendor_finishing_is_outsource_section(self):
        spec = SpecInput(
            finished_width_mm=148, finished_height_mm=210, bleed_mm=3,
            pages=0, has_pages=False,
            components=(ComponentInput(
                role='body', material=_material(),
                colours_front=4, colours_back=0),),
            finishing=(FinishingInput('FOIL'),),
            quantities=(1000,),
        )
        options, _ = pipeline.compute_options(
            spec, [_press()], _support(), EngineConfig())
        sections = {line.section for line in options[0].lines}
        self.assertIn('outsource', sections)
        foil = [line for line in options[0].lines
                if line.section == 'outsource'][0]
        # 400000 setup + 1000*900 = 1.3M > min charge 600k
        self.assertAlmostEqual(foil.amount, 1300000.0)
        self.assertEqual(foil.duration_min, 0.0,
                         "vendor work carries no internal duration")

    def test_paged_catalogue_body_and_cover(self):
        spec = SpecInput(
            finished_width_mm=210, finished_height_mm=297, bleed_mm=3,
            pages=32, has_pages=True,
            components=(
                ComponentInput(role='cover', material=_material(
                    product_id=2, name='Cover 250gsm', unit_cost=3600.0),
                    colours_front=4, colours_back=4),
                ComponentInput(role='body', material=_material(),
                               colours_front=4, colours_back=4),
            ),
            finishing=(FinishingInput('CUT'),
                       FinishingInput('FOIL', apply_to='cover_only')),
            quantities=(2000,),
        )
        options, skipped = pipeline.compute_options(
            spec, [_press()], _support(), EngineConfig())
        self.assertEqual(skipped, [])
        option = options[0]
        cover, body = option.trace['components']
        # cover open 420x297+bleed on 650x920 grip 12: 2×2 landscape = 4-up
        self.assertEqual(cover['ups'], 4)
        self.assertEqual(cover['net_sheets'], 500)
        # body pages 210x297+bleed -> 8 pages/side -> 16/sheet -> 4000 net
        self.assertEqual(body['ups'], 8)
        self.assertEqual(body['net_sheets'], 4000)
        self.assertEqual(option.trace['total_plates'], 16)
