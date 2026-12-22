# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Reference imposition algorithm.

Deliberately simple and replaceable: rectangular n-up fit with bleed and a
gripper margin, testing both orientations. It does NOT attempt mixed
orientations, nesting, work-and-turn optimization or ganging — those are
documented extension points (docs/ESTIMATION_ENGINE.md), not silent claims.
"""
import math


def n_up(piece_w, piece_h, sheet_w, sheet_h, bleed=0.0, gripper=0.0):
    """How many pieces fit on one sheet side. 0 when nothing fits."""
    if min(piece_w, piece_h, sheet_w, sheet_h) <= 0:
        return 0
    pw, ph = piece_w + 2 * bleed, piece_h + 2 * bleed
    usable_w, usable_h = sheet_w, sheet_h - gripper
    if usable_w <= 0 or usable_h <= 0:
        return 0
    portrait = math.floor(usable_w / pw) * math.floor(usable_h / ph)
    landscape = math.floor(usable_w / ph) * math.floor(usable_h / pw)
    return max(portrait, landscape)


def orient_sheet(width, height, min_width=0.0, min_height=0.0,
                 max_width=0.0, max_height=0.0):
    """(width, height) of the sheet as the machine takes it, else None.

    The width × height order on a paper label and on a machine card is only
    a notation: a 1020×720 press runs a 650×920 sheet turned by 90°. The
    declared orientation wins when both fit. A limit of 0 means none.
    """
    for w, h in ((width, height), (height, width)):
        if (w >= min_width and h >= min_height
                and (not max_width or w <= max_width)
                and (not max_height or h <= max_height)):
            return w, h
    return None


def sheets_for_flat(quantity, ups):
    """Press sheets needed for a flat (unpaged) component."""
    if ups <= 0:
        return 0
    return math.ceil(quantity / ups)


def sheets_for_paged(quantity, pages, page_ups):
    """Press sheets for a paged body: page_ups pages per side, duplex.

    Reference model: pages_per_sheet = page_ups × 2 (front+back). Real
    signature planning (8/16-page sections, creep) is an extension point.
    """
    pages_per_sheet = page_ups * 2
    if pages_per_sheet <= 0:
        return 0
    return math.ceil(quantity * pages / pages_per_sheet)


def forms_for_paged(pages, page_ups):
    """Different press forms of a paged body. One form is one sheet printed
    on both sides, i.e. 2 × page_ups pages; a partial last form is a form of
    its own."""
    return math.ceil(pages / (page_ups * 2)) if page_ups > 0 else 0


def sheets_for_forms(quantity, pages, page_ups):
    """Press sheets for a paged body printed form by form.

    Every full form runs once per copy. A partial last form is repeated on
    the sheet as many whole times as it fits (4 pages left on a 16-page
    sheet: 4 copies per sheet); what cannot be filled stays blank.
    """
    pages_per_sheet = page_ups * 2
    if pages_per_sheet <= 0:
        return 0
    full_forms, rest = divmod(pages, pages_per_sheet)
    sheets = full_forms * math.ceil(quantity)
    if rest:
        sheets += math.ceil(quantity / (pages_per_sheet // rest))
    return sheets


def apply_waste(net_sheets, setup_sheets, run_waste_pct):
    """Total sheets including make-ready and running waste."""
    run_waste = math.ceil(net_sheets * run_waste_pct / 100.0)
    return net_sheets + run_waste + math.ceil(setup_sheets)
