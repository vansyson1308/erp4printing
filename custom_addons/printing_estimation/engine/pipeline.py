# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Deterministic estimation pipeline.

compute_options(spec, printing_resources, support_resources, config)
    -> list[OptionResult], list[str skipped-route reasons]

One OptionResult per (quantity × feasible printing route). All costing is
driven by typed resource data — never by record names. Every line carries
its resolved rate and source so approved estimates stay reproducible.
"""
import math

from . import imposition
from .inputs import CostLine, OptionResult, RouteNotFeasible

SIDES_LABEL = {1: '1 side', 2: '2 sides'}


def compute_options(spec, printing_resources, support_resources, config):
    """support_resources: {process_code: ResourceInput} for prepress,
    finishing and packing processes referenced by the spec (plus 'PLATE'-like
    plate process resolved by quantity_basis == 'plate').

    Returns (options, skipped) where each skipped entry is a structured
    dict: {resource, process, quantity, reason} — one per evaluated
    (route × quantity) that could not run, with a human-readable reason.
    """
    options, skipped = [], []
    for quantity in spec.quantities:
        for press in printing_resources:
            try:
                options.append(
                    _compute_option(spec, quantity, press,
                                    support_resources, config))
            except RouteNotFeasible as reason:
                skipped.append({
                    'resource': press.name,
                    'process': press.process_name,
                    'quantity': quantity,
                    'reason': str(reason),
                })
    return options, skipped


def _compute_option(spec, quantity, press, support_resources, config):
    lines = []
    trace = {'quantity': quantity, 'route': press.name, 'components': []}
    components = _compute_components(spec, quantity, press, config, trace)

    total_sheets = sum(c['total_sheets'] for c in components)
    total_impressions = sum(c['impressions'] for c in components)
    total_plates = sum(c['plates'] for c in components)

    for comp in components:
        material = comp['material']
        lines.append(CostLine(
            section='material',
            description=f"{material.name} ({comp['role']}, "
                        f"{comp['ups']}-up, {comp['total_sheets']} sheets "
                        f"incl. {comp['waste_sheets']} waste)",
            quantity=comp['total_sheets'], uom_label='sheets',
            rate=material.unit_cost, rate_source=material.cost_source,
            amount=comp['total_sheets'] * material.unit_cost,
            product_id=material.product_id,
        ))

    if press.requires_plates and total_plates:
        plate_resource = _plate_resource(support_resources)
        if plate_resource is None:
            raise RouteNotFeasible(
                "No plate-making resource is configured. Add one under "
                "Configuration → Production Resources.")
        lines.append(_resource_line(
            plate_resource, total_plates, 'plates', section='prepress'))

    lines.append(_printing_line(press, total_impressions))

    for finishing in spec.finishing:
        resource = support_resources.get(finishing.process_code)
        if resource is None:
            raise RouteNotFeasible(
                f"No production resource is configured for "
                f"{finishing.process_code}. Add a machine or vendor under "
                f"Configuration → Production Resources.")
        work_qty = _finishing_work_quantity(
            resource, finishing, quantity, components, total_impressions)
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
        lines.append(CostLine(
            section='overhead',
            description=f"Overhead {config.overhead_pct:g}% (policy)",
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
        'subtotal_before_overhead': subtotal,
        'planned_cost': planned_cost,
        'margin_pct': config.margin_pct,
        'overhead_pct': config.overhead_pct,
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


def _compute_components(spec, quantity, press, config, trace):
    results = []
    for component in spec.components:
        material = component.material
        if not press.sheet_fits(material.sheet_width_mm,
                                material.sheet_height_mm):
            raise RouteNotFeasible(
                f"The selected {material.sheet_width_mm:g} × "
                f"{material.sheet_height_mm:g} mm sheet "
                f"({material.name}) is outside this machine's configured "
                f"sheet-size range.{_sheet_bounds_text(press)}")
        max_colours = max(component.colours_front, component.colours_back)
        if press.max_colours and max_colours > press.max_colours:
            raise RouteNotFeasible(
                f"This job needs {max_colours} colours; the machine is "
                f"configured for up to {press.max_colours}.")

        piece_w, piece_h = _piece_size(spec, component)
        ups = imposition.n_up(
            piece_w, piece_h,
            material.sheet_width_mm, material.sheet_height_mm,
            bleed=spec.bleed_mm, gripper=config.gripper_mm)
        if ups <= 0:
            raise RouteNotFeasible(
                f"The {component.role} piece ({piece_w:g} × {piece_h:g} mm "
                f"incl. bleed) does not fit on the "
                f"{material.sheet_width_mm:g} × "
                f"{material.sheet_height_mm:g} mm sheet.")

        if spec.has_pages and component.role == 'body':
            net_sheets = imposition.sheets_for_paged(
                quantity, spec.pages, ups)
        else:
            net_sheets = imposition.sheets_for_flat(quantity, ups)

        total_sheets = imposition.apply_waste(
            net_sheets, press.waste_setup_sheets, press.waste_run_pct)
        sides = 2 if (component.colours_back
                      or (spec.has_pages and component.role == 'body')) else 1
        passes = 1 if (sides == 1 or press.is_perfecting) else 2
        impressions = total_sheets * passes
        plates = ((component.colours_front + component.colours_back)
                  if press.requires_plates else 0)

        data = {
            'role': component.role,
            'material': material,
            'ups': ups,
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


def _finishing_work_quantity(resource, finishing, quantity, components,
                             total_impressions):
    if finishing.apply_to == 'cover_only':
        components = [c for c in components if c['role'] == 'cover']
    elif finishing.apply_to == 'body_only':
        components = [c for c in components if c['role'] != 'cover']
    basis = resource.quantity_basis
    if basis == 'press_sheet':
        return sum(c['total_sheets'] for c in components)
    if basis == 'finished_unit':
        return quantity
    if basis == 'impression':
        return total_impressions
    if basis == 'fixed':
        return 1
    if basis == 'plate':
        return 0
    return quantity


def _run_cost(resource, work_qty):
    basis = resource.run_rate_basis
    if basis == 'per_1000_impressions':
        return work_qty / 1000.0 * resource.run_rate_value
    if basis == 'per_hour':
        hours = (work_qty / resource.run_speed_per_hour
                 if resource.run_speed_per_hour else 0.0)
        hours += resource.setup_time_min / 60.0
        return hours * resource.run_rate_value
    # per_click / per_sheet / per_unit are all linear
    return work_qty * resource.run_rate_value


def _duration_min(resource, work_qty):
    minutes = resource.setup_time_min
    if resource.run_speed_per_hour:
        minutes += work_qty / resource.run_speed_per_hour * 60.0
    return minutes


def _resource_line(resource, work_qty, uom_label, section):
    amount = resource.setup_cost + _run_cost(resource, work_qty)
    amount = max(amount, resource.min_charge)
    return CostLine(
        section=section,
        description=f"{resource.process_name} — {resource.name} "
                    f"({work_qty:g} {uom_label})",
        quantity=work_qty, uom_label=uom_label,
        rate=resource.run_rate_value,
        rate_source=f"resource:{resource.run_rate_basis}",
        amount=amount,
        process_code=resource.process_code,
        resource_id=resource.id,
        duration_min=(_duration_min(resource, work_qty)
                      if resource.resource_type == 'workcenter' else 0.0),
        workcenter_id=resource.workcenter_id,
    )


def _printing_line(press, impressions):
    line = _resource_line(press, impressions, 'impressions', section='printing')
    return line


def _sheet_bounds_text(press):
    """Configured bounds sentence — only from real configuration data."""
    if press.max_sheet_width_mm and press.max_sheet_height_mm:
        text = (f" Supported: up to {press.max_sheet_width_mm:g} × "
                f"{press.max_sheet_height_mm:g} mm")
        if press.min_sheet_width_mm and press.min_sheet_height_mm:
            text += (f" (minimum {press.min_sheet_width_mm:g} × "
                     f"{press.min_sheet_height_mm:g} mm)")
        return text + "."
    return ""


def _plate_resource(support_resources):
    for resource in support_resources.values():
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
