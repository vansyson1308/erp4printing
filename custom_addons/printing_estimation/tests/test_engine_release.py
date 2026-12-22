# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Upgrade scripts only run when the addon version reaches their folder."""
import ast
from pathlib import Path

from odoo.tests import BaseCase as TestCase, tagged

ADDONS = Path(__file__).resolve().parents[2]


def _version(text):
    return tuple(int(part) for part in text.split('.'))


@tagged('standard', 'at_install', 'printing_engine')
class TestRelease(TestCase):

    def test_manifest_version_reaches_the_newest_migration(self):
        folders = list(ADDONS.glob('printing_*/migrations/*/'))
        self.assertTrue(folders)
        for folder in folders:
            manifest = ast.literal_eval(
                (folder.parents[1] / '__manifest__.py').read_text(
                    encoding='utf-8'))
            self.assertGreaterEqual(
                _version(manifest['version']), _version(folder.name),
                f"{folder} would never run")
