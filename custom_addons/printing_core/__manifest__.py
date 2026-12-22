# Part of the Printing ERP Reference Product. License: LGPL-3.
{
    'name': 'Prentiq — Core',
    'version': '0.2.0',
    'category': 'Manufacturing/Printing',
    'summary': 'Printing master data: processes, capabilities, materials, specifications',
    'description': """
Printing ERP Reference Product — Core Domain
=============================================
Reusable printing master data and specification semantics:

* Printing processes (WHAT must happen) separated from execution resources.
* Typed capability and rate mappings to work centers and vendors.
* Printing material metadata on standard Odoo products.
* Machine constraints on standard MRP work centers.
* Product families (specification templates) for configurable spec UX.
* First-class, versionable printing specification with locking lifecycle.

Demo data included in this module is synthetic DEMO / REFERENCE DATA and
does not represent any real company's rates or practices.
""",
    'author': 'Printing ERP Reference Product',
    'license': 'LGPL-3',
    'depends': ['mrp', 'product', 'mail'],
    'data': [
        'security/printing_security.xml',
        'security/ir.model.access.csv',
        'security/printing_rules.xml',
        'data/printing_sequences.xml',
        'views/printing_process_views.xml',
        'views/printing_product_family_views.xml',
        'views/printing_spec_views.xml',
        'views/product_template_views.xml',
        'views/mrp_workcenter_views.xml',
        'views/printing_menus.xml',
    ],
    'demo': [
        'demo/demo_partners.xml',
        'demo/demo_workcenters.xml',
        'demo/demo_processes.xml',
        'demo/demo_materials.xml',
        'demo/demo_resources.xml',
        'demo/demo_families.xml',
    ],
    # Internal implementation unit: the visible application is the Prentiq
    # root menu, not this technical module.
    'application': False,
    'installable': True,
    'assets': {
        'web.assets_backend': [
            'printing_core/static/src/js/prentiq_title.js',
        ],
    },
}
