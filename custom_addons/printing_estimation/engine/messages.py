# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Every sentence the engine can say, as code + parameters.

The engine has no user and no language. It emits structured messages; the
ORM layer renders them in the reader's language when they are displayed
(models/engine_text.py). ``render`` without a translator gives the English
text that is stored next to the structured one as a fallback.
"""


def _lt(source):
    """Mark a literal for the translation export (Odoo collects ``_lt``)."""
    return source


TEMPLATES = {
    # --- why a route or a machine is excluded ---
    'sheet_out_of_range': _lt(
        "The selected %(sheet)s mm sheet (%(material)s) is outside this "
        "machine's configured sheet-size range."),
    'sheet_out_of_range_max': _lt(
        "The selected %(sheet)s mm sheet (%(material)s) is outside this "
        "machine's configured sheet-size range. Supported: up to "
        "%(maximum)s mm."),
    'sheet_out_of_range_min_max': _lt(
        "The selected %(sheet)s mm sheet (%(material)s) is outside this "
        "machine's configured sheet-size range. Supported: up to "
        "%(maximum)s mm (minimum %(minimum)s mm)."),
    'colours_exceeded': _lt(
        "This job needs %(needed)s colours; the machine is configured for "
        "up to %(available)s."),
    'piece_does_not_fit': _lt(
        "The %(role)s piece (%(piece)s mm, plus bleed) does not fit on the "
        "%(sheet)s mm sheet."),
    'no_plate_resource': _lt(
        "No plate-making resource is configured. Add one under "
        "Configuration → Production Resources."),
    'no_finishing_resource': _lt(
        "No production resource is configured for %(process)s. Add a machine "
        "or vendor under Configuration → Production Resources."),
    'no_capable_finishing': _lt(
        "No machine or vendor configured for %(process)s can take the "
        "%(sheet)s mm sheet (%(material)s). Review the sheet-size limits "
        "under Configuration → Production Resources."),
    'finishing_replaced': _lt(
        "The %(sheet)s mm sheet (%(material)s) is outside this machine's "
        "configured sheet-size range; %(replacement)s is used instead."),
    # --- cost line descriptions ---
    'material_line': _lt(
        "%(material)s (%(role)s, %(ups)s-up, %(sheets)s sheets incl. "
        "%(waste)s waste)"),
    'material_line_forms': _lt(
        "%(material)s (%(role)s, %(ups)s-up, %(forms)s press forms, "
        "%(sheets)s sheets incl. %(waste)s waste)"),
    'work_line': _lt("%(process)s — %(resource)s (%(quantity)s %(uom)s)"),
    'overhead_line': _lt("Overhead %(percentage)s%% (policy)"),
    # --- notes that let a reader reconcile quantity × rate with the amount ---
    'note_setup': _lt("incl. %(cost)s setup"),
    'note_setups': _lt("incl. %(count)s setups × %(cost)s"),
    'note_minimum': _lt(
        "minimum charge applied (calculated: %(calculated)s)"),
    # --- vocabulary ---
    'role_body': _lt("body"),
    'role_cover': _lt("cover"),
    'role_insert': _lt("insert"),
    'uom_sheets': _lt("sheets"),
    'uom_units': _lt("units"),
    'uom_impressions': _lt("impressions"),
    'uom_plates': _lt("plates"),
    'uom_setup': _lt("setup"),
    'uom_job': _lt("job"),
    'rate_estimating_rate': _lt("Estimating rate"),
    'rate_standard_cost': _lt("Standard cost"),
    'rate_standard_cost(fallback)': _lt(
        "Standard cost (preferred rate not set)"),
    'rate_supplier': _lt("Vendor price: %(vendor)s"),
    # The price of the smallest quantity the vendor sells, on a smaller job.
    'rate_supplier_min': _lt(
        "Vendor price: %(vendor)s (minimum quantity %(quantity)s)"),
    'rate_overhead_policy': _lt("Overhead policy (%% of cost)"),
    'rate_resource:per_hour': _lt("Rate card, per hour"),
    'rate_resource:per_1000_impressions': _lt(
        "Rate card, per 1000 impressions"),
    'rate_resource:per_click': _lt("Rate card, per click"),
    'rate_resource:per_sheet': _lt("Rate card, per sheet"),
    'rate_resource:per_unit': _lt("Rate card, per unit"),
}


def message(code, **params):
    """JSON-serializable message. Numbers stay numbers (formatted for the
    reader), a parameter may itself be a message."""
    return {'code': code, 'params': params}


def size(width, height):
    return f"{width:g} × {height:g}"


def format_number(value):
    text = f"{value:,.2f}"
    return text.rstrip('0').rstrip('.')


def render(msg, translate=None, number=format_number):
    """Text of a message, or '' when the code is unknown (a message stored
    by another version of the engine)."""
    template = TEMPLATES.get(msg['code'])
    if template is None:
        return ''
    params = {}
    for key, value in msg.get('params', {}).items():
        if isinstance(value, dict):
            value = render(value, translate, number)
        elif isinstance(value, (int, float)):
            value = number(value)
        params[key] = value
    return (translate(template) if translate else template) % params
