# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Deterministic estimation pipeline.

compute_options(spec, printing_resources, support_resources, config)
    -> list[OptionResult], list[str skipped-route reasons]

One OptionResult per (quantity × feasible printing route). All costing is
driven by typed resource data — never by record names. Every line carries
its resolved rate, source and structured description so approved estimates stay reproducible.
"""
import math

from . import imposition, messages
from .inputs import CostLine, OptionResult, ResourceInput, RouteNotFeasible
from .messages import message


def compute_options(spec, printing_resources, support_resources, config):
    """support_resources: {process_code: candidates} for prepress, finishing
    and packing processes referenced by the spec (plus 'PLATE'-like plate
    process resolved by quantity_basis == 'plate'). Candidates are one
    ResourceInput or a sequence of them, preferred first.

    Returns (options, skipped) where each skipped entry is a structured
    dict: {resource, process, quantity, reason, message}. An entry is either
    a printing route that could not run a quantity, or a preferred finishing
    machine that was passed over for one that can take the sheet. ``reason``
    is the English text of ``message``.
    """
    options, skipped = [], []
    for quantity in spec.quantities:
        for press in printing_resources:
            passed_over = []
            try:
                options.append(
                    _compute_option(spec, quantity, press,
                                    support_resources, config, passed_over))
            except RouteNotFeasible as error:
                skipped.append(_skipped(press, quantity, error.message))
            else:
                # Several presses reach the same finishing machine: say once.
                skipped += [entry for entry in passed_over
                            if entry not in skipped]
    return options, skipped


def _skipped(resource, quantity, msg):
    return {
        'resource': resource.name,
        'process': resource.process_name,
        'quantity': quantity,
        'reason': messages.render(msg),
        'message': msg,
    }


def _compute_option(spec, quantity, press, support_resources, config,
                    passed_over):
    lines = []
    trace = {'quantity': quantity, 'route': press.name, 'components': []}
    components = _compute_components(spec, quantity, press, config, trace)

    total_sheets = sum(c['total_sheets'] for c in components)
    total_impressions = sum(c['impressions'] for c in components)
    total_plates = sum(c['plates'] for c in components)
    # Without form counting the rate card's setup is charged once per job;
    # with it, once per form. A plateless press changes a file, not a form.
    press_setups = (sum(c['forms'] for c in components)
                    if config.count_forms and press.requires_plates else 1)

    lines += _material_lines(components)

    if press.requires_plates and total_plates:
        plate_resource = _plate_resource(support_resources)
        if plate_resource is None:
            raise RouteNotFeasible('no_plate_resource')
        lines.append(_resource_line(
            plate_resource, total_plates, 'plates', section='prepress'))

    lines.append(_resource_line(
        press, total_impressions, 'impressions', section='printing',
        setups=press_setups))

    for finishing in spec.finishing:
        worked = _finished_components(finishing, components)
        if not worked:
            # Nothing of that kind is printed (e.g. cover-only, no cover).
            continue
        resource = _finishing_resource(
            finishing, support_resources, worked, quantity, passed_over)
        work_qty = _finishing_work_quantity(resource, quantity, worked)
        if work_qty <= 0:
            continue
        section = ('outsource' if resource.resource_type == 'vendor'
                   else 'packing' if resource.process_category == 'packing'
                   else 'finishing')
        lines.append(_resource_line(
            resource, work_qty, _basis_label(resource.quantity_basis),
            section=section))

    subtotal = sum(line.amount for line in lines)
    if config.overhead_pct:
        lines.append(_cost_line(
            [message('overhead_line', percentage=config.overhead_pct)],
            section='overhead',
            quantity=1.0, uom_label='job',
            rate=config.overhead_pct, rate_source='overhead_policy',
            amount=subtotal * config.overhead_pct / 100.0,
        ))

    planned_cost = sum(line.amount for line in lines)
    unit_cost = planned_cost / quantity if quantity else 0.0
    price_unit = unit_cost * (1 + config.margin_pct / 100.0)

    trace.update({
        'total_sheets': total_sheets,
        'total_impressions': total_impressions,
        'total_plates': total_plates,
        'press_setups': press_setups,
        'subtotal_before_overhead': subtotal,
        'planned_cost': planned_cost,
        'margin_pct': config.margin_pct,
        'overhead_pct': config.overhead_pct,
        'count_forms': config.count_forms,
        'lines': [vars(line) for line in lines],
    })
    return OptionResult(
        quantity=quantity,
        route_name=press.name,
        printing_resource_id=press.id,
        lines=lines,
        planned_cost=planned_cost,
        unit_cost=unit_cost,
        price_unit=price_unit,
        price_total=price_unit * quantity,
        margin_pct=config.margin_pct,
        trace=trace,
    )


def _cost_line(parts, **values):
    """Cost line described by its first message; the rest are notes."""
    return CostLine(
        description=messages.render(parts[0]), messages=parts, **values)


def _material_lines(components):
    # Cover and body on the same paper are bought together.
    bought = {}
    for comp in components:
        product = comp['material'].product_id
        bought[product] = bought.get(product, 0) + comp['total_sheets']
    lines = []
    for comp in components:
        material = comp['material']
        rate, source = material.rate_for(bought[material.product_id])
        values = {
            'material': material.name,
            'role': message(f"role_{comp['role']}"),
            'ups': comp['ups'],
            'sheets': comp['total_sheets'],
            'waste': comp['waste_sheets'],
        }
        if comp['forms'] > 1:
            text = message('material_line_forms', forms=comp['forms'],
                           **values)
        else:
            text = message('material_line', **values)
        lines.append(_cost_line(
            [text], section='material',
            quantity=comp['total_sheets'], uom_label='sheets',
            rate=rate, rate_source=source,
            amount=comp['total_sheets'] * rate,
            product_id=material.product_id,
        ))
    return lines


def _compute_components(spec, quantity, press, config, trace):
    results = []
    for component in spec.components:
        material = component.material
        sheet = press.orient_sheet(material.sheet_width_mm,
                                   material.sheet_height_mm)
        if sheet is None:
            raise _sheet_not_supported(press, material)
        max_colours = max(component.colours_front, component.colours_back)
        if press.max_colours and max_colours > press.max_colours:
            raise RouteNotFeasible(
                'colours_exceeded', needed=max_colours,
                available=press.max_colours)

        piece_w, piece_h = _piece_size(spec, component)
        ups = imposition.n_up(
            piece_w, piece_h, *sheet,
            bleed=spec.bleed_mm, gripper=config.gripper_mm)
        if ups <= 0:
            raise RouteNotFeasible(
                'piece_does_not_fit',
                role=message(f'role_{component.role}'),
                piece=messages.size(piece_w, piece_h),
                sheet=messages.size(*sheet))

        paged = spec.has_pages and component.role == 'body'
        count_forms = config.count_forms and press.requires_plates
        forms = 1
        if not paged:
            net_sheets = imposition.sheets_for_flat(quantity, ups)
        elif count_forms:
            forms = imposition.forms_for_paged(spec.pages, ups)
            net_sheets = imposition.sheets_for_forms(
                quantity, spec.pages, ups)
        else:
            net_sheets = imposition.sheets_for_paged(
                quantity, spec.pages, ups)
        if count_forms and not max_colours:
            # Blank paper is no form: nothing to mount or to make ready.
            forms = 0

        total_sheets = imposition.apply_waste(
            net_sheets, press.waste_setup_sheets * forms, press.waste_run_pct)
        sides = 2 if component.colours_back or paged else 1
        passes = 1 if (sides == 1 or press.is_perfecting) else 2
        impressions = total_sheets * passes
        plates = ((component.colours_front + component.colours_back) * forms
                  if press.requires_plates else 0)

        data = {
            'role': component.role,
            'material': material,
            'ups': ups,
            'forms': forms,
            'net_sheets': net_sheets,
            'waste_sheets': total_sheets - net_sheets,
            'total_sheets': total_sheets,
            'sides': sides,
            'passes': passes,
            'impressions': impressions,
            'plates': plates,
        }
        results.append(data)
        trace['components'].append({
            **{k: v for k, v in data.items() if k != 'material'},
            'material': material.name,
            'piece_size': [piece_w, piece_h],
        })
    return results


def _piece_size(spec, component):
    if component.role == 'cover':
        width = spec.open_width_mm or (2 * spec.finished_width_mm)
        height = spec.open_height_mm or spec.finished_height_mm
        return width, height
    if spec.has_pages and component.role == 'body':
        # body imposition is page-based
        return spec.finished_width_mm, spec.finished_height_mm
    width = spec.open_width_mm or spec.finished_width_mm
    height = spec.open_height_mm or spec.finished_height_mm
    return width, height


def _finished_components(finishing, components):
    if finishing.apply_to == 'cover_only':
        return [c for c in components if c['role'] == 'cover']
    if finishing.apply_to == 'body_only':
        return [c for c in components if c['role'] != 'cover']
    return components


def _candidates(support_resources, process_code):
    found = support_resources.get(process_code) or ()
    return (found,) if isinstance(found, ResourceInput) else tuple(found)


def _finishing_resource(finishing, support_resources, components, quantity,
                        passed_over):
    """First candidate that can take the sheets of this operation.

    Sheet limits only bind work that is done on press sheets; a stitcher or
    a packing table never sees one.
    """
    candidates = _candidates(support_resources, finishing.process_code)
    if not candidates:
        raise RouteNotFeasible(
            'no_finishing_resource',
            process=finishing.process_name or finishing.process_code)
    unable = []
    for resource in candidates:
        blocking = None
        if resource.quantity_basis in ('press_sheet', 'impression'):
            blocking = next(
                (c['material'] for c in components
                 if not resource.sheet_fits(c['material'].sheet_width_mm,
                                            c['material'].sheet_height_mm)),
                None)
        if blocking is None:
            passed_over += [
                _skipped(other, quantity, message(
                    'finishing_replaced', material=material.name,
                    sheet=messages.size(material.sheet_width_mm,
                                        material.sheet_height_mm),
                    replacement=resource.name))
                for other, material in unable]
            return resource
        unable.append((resource, blocking))
    resource, material = unable[0]
    raise RouteNotFeasible(
        'no_capable_finishing', process=resource.process_name,
        material=material.name,
        sheet=messages.size(material.sheet_width_mm,
                            material.sheet_height_mm))


def _finishing_work_quantity(resource, quantity, components):
    basis = resource.quantity_basis
    if basis == 'press_sheet':
        return sum(c['total_sheets'] for c in components)
    if basis == 'impression':
        return sum(c['impressions'] for c in components)
    if basis == 'fixed':
        return 1
    if basis == 'plate':
        return 0
    return quantity


def _run_cost(resource, work_qty, setups):
    basis = resource.run_rate_basis
    if basis == 'per_1000_impressions':
        return work_qty / 1000.0 * resource.run_rate_value
    if basis == 'per_hour':
        hours = (work_qty / resource.run_speed_per_hour
                 if resource.run_speed_per_hour else 0.0)
        hours += setups * resource.setup_time_min / 60.0
        return hours * resource.run_rate_value
    # per_click / per_sheet / per_unit are all linear
    return work_qty * resource.run_rate_value


def _duration_min(resource, work_qty, setups):
    minutes = setups * resource.setup_time_min
    if resource.run_speed_per_hour:
        minutes += work_qty / resource.run_speed_per_hour * 60.0
    return minutes


def _resource_line(resource, work_qty, uom_label, section, setups=1):
    calculated = (setups * resource.setup_cost
                  + _run_cost(resource, work_qty, setups))
    parts = [message(
        'work_line', process=resource.process_name, resource=resource.name,
        quantity=work_qty, uom=message(f'uom_{uom_label}'))]
    # quantity × rate alone does not give the amount: say what is added.
    if resource.setup_cost and setups > 1:
        parts.append(message(
            'note_setups', count=setups, cost=resource.setup_cost))
    elif resource.setup_cost and setups:
        parts.append(message('note_setup', cost=resource.setup_cost))
    if calculated < resource.min_charge:
        parts.append(message('note_minimum', calculated=calculated))
    return _cost_line(
        parts, section=section,
        quantity=work_qty, uom_label=uom_label,
        rate=resource.run_rate_value,
        rate_source=f"resource:{resource.run_rate_basis}",
        amount=max(calculated, resource.min_charge),
        process_code=resource.process_code,
        resource_id=resource.id,
        duration_min=(_duration_min(resource, work_qty, setups)
                      if resource.resource_type == 'workcenter' else 0.0),
        workcenter_id=resource.workcenter_id,
    )


def _sheet_not_supported(press, material):
    """Quotes the machine's limits, only from real configuration data."""
    code = 'sheet_out_of_range'
    values = {
        'material': material.name,
        'sheet': messages.size(material.sheet_width_mm,
                               material.sheet_height_mm),
    }
    if press.max_sheet_width_mm and press.max_sheet_height_mm:
        code = 'sheet_out_of_range_max'
        values['maximum'] = messages.size(press.max_sheet_width_mm,
                                          press.max_sheet_height_mm)
        if press.min_sheet_width_mm and press.min_sheet_height_mm:
            code = 'sheet_out_of_range_min_max'
            values['minimum'] = messages.size(press.min_sheet_width_mm,
                                              press.min_sheet_height_mm)
    return RouteNotFeasible(code, **values)


def _plate_resource(support_resources):
    for code in support_resources:
        for resource in _candidates(support_resources, code):
            if resource.quantity_basis == 'plate':
                return resource
    return None


def _basis_label(basis):
    return {
        'press_sheet': 'sheets',
        'finished_unit': 'units',
        'impression': 'impressions',
        'plate': 'plates',
        'fixed': 'setup',
    }.get(basis, 'units')


def round_money(value, rounding=1.0):
    """Round a monetary amount to the currency rounding (VND: 1)."""
    if rounding <= 0:
        return value
    return math.floor(value / rounding + 0.5) * rounding
