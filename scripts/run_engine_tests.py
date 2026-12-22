#!/usr/bin/env python3
# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Run the pure engine tests without the ERP runtime or a database.

    python3 scripts/run_engine_tests.py

The estimating engine is plain Python, so its tests (test_engine*.py) only
need the few runtime names stubbed below. The same files also run in the
full product suite. A test that needs more than this stub does not belong
in a test_engine*.py file.
"""
import importlib
import sys
import types
import unittest
from pathlib import Path

ADDONS = Path(__file__).resolve().parent.parent / 'custom_addons'


def _package(name, path=None):
    module = types.ModuleType(name)
    module.__path__ = [str(path)] if path else []
    sys.modules[name] = module
    return module


def _stub_runtime():
    _package('odoo')
    _package('odoo.addons')
    tests = _package('odoo.tests')
    tests.BaseCase = unittest.TestCase
    tests.tagged = lambda *tags: lambda cls: cls


def _load_suite():
    suite = unittest.TestSuite()
    for path in sorted(ADDONS.glob('*/tests/test_engine*.py')):
        # Registering bare packages keeps the addon's real __init__ files,
        # which import the ORM models, from running.
        addon = f'odoo.addons.{path.parts[-3]}'
        if addon not in sys.modules:
            _package(addon, path.parents[1])
            _package(f'{addon}.tests', path.parent)
        module = importlib.import_module(f'{addon}.tests.{path.stem}')
        suite.addTests(
            unittest.defaultTestLoader.loadTestsFromModule(module))
    return suite


if __name__ == '__main__':
    _stub_runtime()
    suite = _load_suite()
    if not suite.countTestCases():
        sys.exit("no engine tests found")
    result = unittest.TextTestRunner().run(suite)
    sys.exit(not result.wasSuccessful())
