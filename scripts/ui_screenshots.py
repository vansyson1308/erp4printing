#!/usr/bin/env python3
# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Photograph the real screens as the demo personas, and check them.

    pip install playwright && playwright install chromium
    python scripts/ui_screenshots.py --out screenshots

Needs a running application with the demo data (http://127.0.0.1:8069, or
--url). For every page and viewport it writes a PNG of what the user sees,
plus a "-full" PNG when the page scrolls, and one summary line.

Exits with status 1 when a page
* does not open or shows an error dialog,
* writes an error to the browser console, or
* is wider than a phone screen (the whole page scrolls sideways; a wide
  table scrolling inside its own box is fine and only reported).

--stage empty photographs the overview of a database without demo data.
--log-pictures REGEX also prints matching pictures into the log, for a
reviewer who can read the log but not download the artifact.
--serve LOG starts docker/entrypoint.sh server for the run (used by CI).
"""
import argparse
import base64
import contextlib
import os
import re
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent

VIEWPORTS = {'desktop': (1440, 900), 'phone': (390, 844)}
PHONE_WIDTH = 390
TIMEOUT_MS = 40_000
# The very first page also waits for the asset bundles to be built.
FIRST_TIMEOUT_MS = 180_000
# A form with a chatter can be endless; this is plenty for a review.
MAX_FULL_HEIGHT = 5000

# Local demo credentials, see README.md.
PASSWORDS = {'admin': 'admin'}
DEMO_PASSWORD = re.search(
    r"^DEMO_PASSWORD = '(.+)'$",
    (ROOT / 'scripts/demo_seed.py').read_text(encoding='utf-8'),
    re.MULTILINE).group(1)

OVERVIEW = '/odoo/action-printing_production.action_prentiq_overview'
SPECS = '/odoo/action-printing_core.action_printing_spec'
ESTIMATES = '/odoo/action-printing_estimation.action_printing_estimate'
QUOTATIONS = '/odoo/action-sale.action_quotations'
JOBS = '/odoo/action-printing_production.action_printing_jobs'
JOB_COSTS = '/odoo/action-printing_production.action_printing_job_cost'
WORK_ORDERS = '/odoo/action-printing_production.action_printing_workorders'
CAPABILITIES = '/odoo/action-printing_core.action_printing_process_resource'

# Phones open the cards instead of the table when a screen has both.
LIST = '.o_list_view, .o_kanban_view'
FORM = '.o_form_view .o_form_sheet, .o_form_view .o_form_nosheet'

MEASURE = """width => {
    const page = document.scrollingElement;
    const shown = element => {
        const name = element.getAttribute('name');
        const classes = [...element.classList].slice(0, 3).join('.');
        return element.tagName.toLowerCase()
            + (classes ? '.' + classes : '') + (name ? `[name=${name}]` : '');
    };
    const inner = [...document.querySelectorAll('.o_content, .o_content *')]
        .filter(e => e.scrollWidth > e.clientWidth + 1
            && ['auto', 'scroll'].includes(getComputedStyle(e).overflowX))
        .slice(0, 3)
        .map(e => `${shown(e)} ${e.scrollWidth}/${e.clientWidth}`);
    const wide = page.scrollWidth <= width + 1 ? []
        : [...document.body.querySelectorAll('*')]
            .filter(e => e.getBoundingClientRect().right > width + 1)
            .slice(0, 5).map(shown);
    const hidden = [...document.querySelectorAll('.o_action_manager, '
            + '.o_action, .o_content, .o_form_view_container')]
        .filter(e => ['auto', 'scroll'].includes(getComputedStyle(e).overflowY))
        .map(e => e.scrollHeight - e.clientHeight);
    return {
        scrollWidth: page.scrollWidth,
        innerWidth: window.innerWidth,
        hidden: Math.max(page.scrollHeight - window.innerHeight, ...hidden),
        inner, wide,
    };
}"""


class Session:
    """One persona in one viewport."""

    def __init__(self, browser, base, login, viewport):
        self.base = base
        width, height = VIEWPORTS[viewport]
        phone = viewport == 'phone'
        self.context = browser.new_context(
            viewport={'width': width, 'height': height},
            is_mobile=phone, has_touch=phone,
            device_scale_factor=2 if phone else 1,
            locale='en-US', timezone_id='Asia/Ho_Chi_Minh')
        self.context.set_default_timeout(TIMEOUT_MS)
        if login:
            result = self.rpc('/web/session/authenticate', {
                'db': os.environ.get('ODOO_DB', 'printing_demo'),
                'login': login,
                'password': PASSWORDS.get(login, DEMO_PASSWORD)})
            if not (result or {}).get('uid'):
                raise RuntimeError(f"cannot log in as {login}")

    def rpc(self, route, params):
        response = self.context.request.post(
            self.base + route, data={'jsonrpc': '2.0', 'params': params},
            timeout=FIRST_TIMEOUT_MS)
        answer = response.json()
        if 'error' in answer:
            raise RuntimeError(
                f"{route}: {answer['error'].get('data', answer['error'])}")
        return answer.get('result')

    def call(self, model, method, *args, **kwargs):
        return self.rpc('/web/dataset/call_kw', {
            'model': model, 'method': method,
            'args': list(args), 'kwargs': kwargs})

    def find(self, model, domain, order='id'):
        ids = self.call(model, 'search', domain, order=order, limit=1)
        if not ids:
            raise RuntimeError(f"no demo {model} matches {domain}")
        return ids[0]


def demo_pages(lan):
    """(name, login, address, selector that proves it loaded, tab)."""
    def estimate_of(title):
        return lan.find('printing.estimate', [('spec_id.title', '=', title)])

    spec = lan.find('printing.spec',
                    [('title', '=', 'Mekong Foods Spring Catalogue')])
    catalogue = estimate_of('Mekong Foods Spring Catalogue')
    # Too stiff for the offset press, so this one has excluded routes.
    cards = estimate_of('Saigon Coffee Barista Cards')
    waiting = estimate_of('Aurora Travel City Guide Flyer')
    option = lan.find('printing.estimate.option',
                      [('estimate_id', '=', catalogue),
                       ('is_committed', '=', True)])
    quotation = lan.find('sale.order', [('state', '=', 'sent')])
    done_job = lan.find('mrp.production', [('is_printing_job', '=', True),
                                           ('state', '=', 'done')])
    active_job = lan.find('mrp.production',
                          [('is_printing_job', '=', True),
                           ('state', 'not in', ('done', 'cancel'))])
    portal = lan.call('sale.order', 'action_preview_sale_order',
                      [quotation])['url']
    if portal.startswith(lan.base):
        portal = portal[len(lan.base):]

    return [
        ('overview', 'lan.tran', OVERVIEW, '.prentiq_overview', None),
        ('overview-vi', 'minh.nguyen', OVERVIEW, '.prentiq_overview', None),
        ('spec-list', 'lan.tran', SPECS, LIST, None),
        ('spec-form', 'lan.tran', f'{SPECS}/{spec}', FORM, None),
        ('estimate-list', 'lan.tran', ESTIMATES, LIST, None),
        ('estimate-options', 'lan.tran', f'{ESTIMATES}/{catalogue}', FORM,
         'options'),
        ('estimate-to-approve-vi', 'minh.nguyen', f'{ESTIMATES}/{waiting}',
         FORM, 'options'),
        ('estimate-excluded-routes', 'lan.tran', f'{ESTIMATES}/{cards}',
         FORM, 'skipped'),
        ('option-cost-buildup', 'lan.tran',
         f'/odoo/printing.estimate.option/{option}', FORM, 'lines'),
        ('quotation-form', 'lan.tran', f'{QUOTATIONS}/{quotation}', FORM,
         None),
        ('portal-quotation', None, portal, '#portal_sale_content', None),
        # The same templates as the PDFs, which this workflow cannot build.
        ('quotation-document', 'lan.tran',
         f'/report/html/sale.report_saleorder/{quotation}', '.article', None),
        ('job-ticket-document', 'quang.pham',
         f'/report/html/printing_production.report_job_ticket/{active_job}',
         '.article', None),
        ('job-list', 'lan.tran', JOBS, LIST, None),
        ('job-form', 'lan.tran', f'{JOBS}/{active_job}', FORM, None),
        ('job-form-operator', 'quang.pham', f'{JOBS}/{active_job}', FORM,
         None),
        ('job-form-estimator', 'minh.nguyen', f'{JOBS}/{active_job}', FORM,
         None),
        ('job-cost-list', 'lan.tran', JOB_COSTS, LIST, None),
        ('job-cost-tab', 'lan.tran', f'{JOB_COSTS}/{done_job}', FORM,
         'printing_job_cost'),
        ('work-orders-operator', 'quang.pham', WORK_ORDERS, LIST, None),
        ('capabilities', 'lan.tran', CAPABILITIES, LIST, None),
    ]


def settle(page):
    """Wait until nothing is loading any more."""
    # Live-update traffic can keep a page busy for good; that is no fault.
    with contextlib.suppress(Exception):
        page.wait_for_load_state('networkidle', timeout=3_000)
    page.evaluate("document.fonts.ready.then(() => true)")
    page.wait_for_timeout(300)


def log_picture(page, label, pattern):
    """Print a small JPEG as text: one line per chunk, then an end mark."""
    if not pattern or not re.search(pattern, label):
        return
    data = base64.b64encode(page.screenshot(
        type='jpeg', quality=60, scale='css', animations='disabled')).decode()
    for start in range(0, len(data), 4000):
        print(f"picture {label} {data[start:start + 4000]}")
    print(f"picture {label} end", flush=True)


def photograph(session, viewport, name, address, selector, tab, out,
               log_pictures=None):
    """Return (summary line, list of problems)."""
    width, height = VIEWPORTS[viewport]
    label = f'{name}-{viewport}'
    errors, problems, size = [], [], None
    page = session.context.new_page()
    page.on('console', lambda message: message.type == 'error'
            and errors.append(f"{message.text} "
                              f"({message.location.get('url', '')})"))
    page.on('pageerror', lambda error: errors.append(f"uncaught: {error}"))
    try:
        page.goto(session.base + address, wait_until='domcontentloaded')
        page.locator(selector).first.wait_for(state='visible')
        settle(page)
        if tab:
            header = page.locator(
                f'.o_notebook_headers .nav-link[name="{tab}"]').first
            header.click()
            settle(page)
            # Put the tab, not the top of the form, into the picture.
            header.evaluate("e => e.scrollIntoView({block: 'start'})")
        if page.locator('.o_error_dialog').count():
            problems.append("error dialog on screen")
        size = page.evaluate(MEASURE, width)
        page.screenshot(path=out / f'{label}.png', animations='disabled')
        if size['hidden'] > 0:
            # The application scrolls inside the window, where a normal
            # full-page picture does not reach: use a taller window.
            page.set_viewport_size({
                'width': width,
                'height': min(height + size['hidden'], MAX_FULL_HEIGHT)})
            settle(page)
            page.screenshot(path=out / f'{label}-full.png',
                            animations='disabled')
        log_picture(page, label, log_pictures)
    except Exception as error:  # noqa: BLE001 - report and continue
        problems.append(f"{type(error).__name__}: "
                        f"{str(error).strip().splitlines()[0]}")
        with contextlib.suppress(Exception):
            page.screenshot(path=out / f'{label}-FAILED.png')
    finally:
        page.close()

    problems += [f"console: {error}" for error in errors]
    notes = []
    measured = '-'
    if size:
        # A phone browser zooms out until an over-wide page fits, so the
        # inner width alone would hide the problem: compare with the screen.
        page_width = max(size['scrollWidth'], size['innerWidth'])
        measured = f"{size['scrollWidth']}/{size['innerWidth']}"
        if page_width > width + 1:
            text = (f"page is {page_width}px wide on a {width}px screen: "
                    + ', '.join(size['wide']))
            (problems if width <= PHONE_WIDTH else notes).append(text)
        notes += [f"scrolls inside: {inner}" for inner in size['inner']]
    line = (f"{'FAIL' if problems else 'ok':4} {name:26} {viewport:8} "
            f"console errors {len(errors):2}  "
            f"scrollWidth/innerWidth {measured}")
    details = [f"       ! {text}" for text in problems]
    details += [f"       - {text}" for text in notes]
    return '\n'.join([line, *details]), problems


def capture(base, stage, out, log_pictures=None):
    lines, failed = [], 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        login = 'admin' if stage == 'empty' else 'lan.tran'
        first = Session(browser, base, login, 'desktop')
        page = first.context.new_page()
        page.goto(base + OVERVIEW, timeout=FIRST_TIMEOUT_MS)
        page.locator('.prentiq_overview').wait_for(timeout=FIRST_TIMEOUT_MS)
        page.close()
        if stage == 'empty':
            pages = [('overview-empty', 'admin', OVERVIEW,
                      '.prentiq_overview', None)]
        else:
            pages = demo_pages(first)
        for viewport in VIEWPORTS:
            sessions = {}
            for name, login, address, selector, tab in pages:
                if viewport == 'phone' and address.startswith('/report/'):
                    continue  # paper, not a screen
                if login not in sessions:
                    sessions[login] = Session(browser, base, login, viewport)
                line, problems = photograph(
                    sessions[login], viewport, name, address, selector, tab,
                    out, log_pictures)
                failed += bool(problems)
                lines.append(line)
                print(line, flush=True)
        browser.close()
    total = f"{len(lines)} pictures checked, {failed} with problems"
    print(total)
    lines.append(total)
    (out / f'summary-{stage}.txt').write_text(
        '\n'.join(lines) + '\n', encoding='utf-8')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(f"### Screens: {stage}\n\n```\n"
                         + '\n'.join(lines) + "\n```\n")
    return failed


@contextlib.contextmanager
def server(base, log_path):
    with open(log_path, 'w', encoding='utf-8') as log:
        process = subprocess.Popen(
            ['bash', 'docker/entrypoint.sh', 'server'], cwd=ROOT,
            stdout=log, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 180
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"server stopped, see {log_path}")
                with contextlib.suppress(urllib.error.URLError, OSError):
                    urllib.request.urlopen(f'{base}/web/health', timeout=5)
                    break
                if time.monotonic() > deadline:
                    raise RuntimeError(f"no answer, see {log_path}")
                time.sleep(1)
            yield
        finally:
            process.terminate()
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                process.kill()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--url', default='http://127.0.0.1:8069')
    parser.add_argument('--out', type=Path, default=Path('screenshots'))
    parser.add_argument('--stage', choices=('demo', 'empty'), default='demo')
    parser.add_argument('--serve', metavar='LOG')
    parser.add_argument('--log-pictures', metavar='REGEX')
    options = parser.parse_args()
    options.out.mkdir(parents=True, exist_ok=True)
    base = options.url.rstrip('/')
    running = (server(base, options.serve) if options.serve
               else contextlib.nullcontext())
    try:
        with running:
            return 1 if capture(base, options.stage, options.out,
                                options.log_pictures) else 0
    except Exception:  # noqa: BLE001 - one clear failure for the log
        traceback.print_exc()
        return 1


if __name__ == '__main__':
    sys.exit(main())
