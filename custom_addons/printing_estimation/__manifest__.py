# Part of the Printing ERP Reference Product. License: LGPL-3.
{
    'name': 'Prentiq — Estimation',
    'version': '0.2.0',
    'category': 'Manufacturing/Printing',
    'summary': 'Deterministic printing estimation: options, versions, quotations',
    'description': """
Printing ERP Reference Product — Estimation
============================================
Deterministic, explainable, configuration-driven estimation:

* Pure-python calculation engine (side-effect free, golden-testable).
* Estimate versions with immutable approved snapshots.
* Quantity/route options as real commercial alternatives.
* Cost-basis policy decoupled from inventory valuation.
* Quotation generation with committed-option linkage.

Reference estimating policies (offset-like and digital-like) demonstrate
the engine with synthetic DEMO data; they are not client formulas.
""",
    'author': 'Printing ERP Reference Product',
    'license': 'LGPL-3',
    'depends': ['printing_core', 'sale_management', 'sale_margin', 'crm'],
    'data': [
        'security/ir.model.access.csv',
        'security/printing_estimation_rules.xml',
        'data/printing_estimation_sequences.xml',
        'views/printing_estimate_views.xml',
        'views/sale_order_views.xml',
        'views/crm_lead_views.xml',
        'views/res_config_settings_views.xml',
        'views/portal_templates.xml',
        'views/printing_estimation_menus.xml',
        'report/printing_estimate_report.xml',
    ],
    'installable': True,
}
