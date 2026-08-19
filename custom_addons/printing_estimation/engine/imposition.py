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


def apply_waste(net_sheets, setup_sheets, run_waste_pct):
    """Total sheets including make-ready and running waste."""
    run_waste = math.ceil(net_sheets * run_waste_pct / 100.0)
    return net_sheets + run_waste + math.ceil(setup_sheets)
