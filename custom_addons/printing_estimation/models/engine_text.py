# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Engine messages in the reader's language and number format."""
import re

from odoo.tools.misc import formatLang

from ..engine import messages


def engine_text(env, msg, fallback=''):
    """``fallback`` covers rows stored before messages were structured."""
    if not msg:
        return fallback
    return messages.render(
        msg,
        # The literals live in engine/messages.py, where the translation
        # export collects them for this module.
        translate=lambda source: env._(source),
        number=lambda value: formatLang(
            env, value, digits=0 if value == int(value) else 2),
    ) or fallback


def rate_source_text(env, rate_source):
    source = rate_source or ''
    if source.startswith('supplier:'):
        vendor = source.partition(':')[2]
        msg = messages.message('rate_supplier', vendor=vendor)
        # Written by _supplier_price_breaks().
        below = re.fullmatch(r'(.*) \(min ([\d.e+]+)\)', vendor)
        if below:
            msg = messages.message(
                'rate_supplier_min', vendor=below[1],
                quantity=float(below[2]))
    else:
        msg = messages.message(f'rate_{source}')
    return engine_text(env, msg, source)
