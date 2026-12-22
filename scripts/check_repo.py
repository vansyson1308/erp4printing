#!/usr/bin/env python3
# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Repository checks that need nothing but Python; run by CI.

    python3 scripts/check_repo.py

* every addon XML file is well-formed;
* the three addons share one version and LGPL-3, and CHANGELOG.md has a
  heading for that version;
* every relative link in the Markdown files points at an existing file.
"""
import ast
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADDONS = ('printing_core', 'printing_estimation', 'printing_production')
# [text](target), [text](target "title") and <img src="target">
LINK = re.compile(r'\]\(\s*<?([^)\s>]+)[^)]*\)|(?:src|href)="([^"]+)"')
CODE = re.compile(r'```.*?```|`[^`\n]*`', re.DOTALL)


def check_xml():
    for path in (ROOT / 'custom_addons').rglob('*.xml'):
        try:
            ET.parse(path)
        except ET.ParseError as error:
            yield f"{path.relative_to(ROOT)}: {error}"


def check_versions():
    versions = {}
    for addon in ADDONS:
        manifest = ast.literal_eval(
            (ROOT / 'custom_addons' / addon / '__manifest__.py').read_text(
                encoding='utf-8'))
        versions[addon] = manifest.get('version')
        if manifest.get('license') != 'LGPL-3':
            yield f"{addon}: license is not LGPL-3"
    if len(set(versions.values())) != 1:
        yield f"addon versions differ: {versions}"
        return
    version = versions[ADDONS[0]]
    changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    # Matches "## v0.1.1 RC1 — date" for 0.1.1, but not "## v0.1.10".
    if not re.search(rf'^## v?{re.escape(str(version))}(?![\w.])',
                     changelog, re.MULTILINE):
        yield f"CHANGELOG.md has no '## v{version}' heading"


def check_links():
    # Tracked files only: a fetched runtime may sit in the same folder.
    tracked = subprocess.run(
        ['git', 'ls-files', '-z', '*.md'], cwd=ROOT, check=True,
        capture_output=True, text=True).stdout.split('\0')
    for name in filter(None, tracked):
        path = ROOT / name
        if not path.exists():
            continue
        text = CODE.sub('', path.read_text(encoding='utf-8'))
        for match in LINK.finditer(text):
            target = (match[1] or match[2]).split('#')[0]
            if not target or re.match(r'[a-z][a-z0-9+.-]*:', target):
                continue
            if not (path.parent / target).exists():
                yield f"{name}: broken link {target}"


if __name__ == '__main__':
    problems = [*check_xml(), *check_versions(), *check_links()]
    print('\n'.join(problems) or "repository checks passed")
    sys.exit(bool(problems))
