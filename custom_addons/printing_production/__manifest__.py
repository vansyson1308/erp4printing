# Part of the Printing ERP Reference Product. License: LGPL-3.
{
    'name': 'Prentiq — Production',
    'version': '0.1.1',
    'category': 'Manufacturing/Printing',
    'summary': 'Print jobs over standard MRP: BoM snapshots, gates, job costing',
    'description': """
Printing ERP Reference Product — Production
============================================
Print Job orchestration on standard Odoo Manufacturing (Candidate B of the
validated architecture spike):

* Committed estimate option to generated job-specific BoM snapshot to
  standard Manufacturing Order (components, operations, dependencies).
* Job Ticket extension of mrp.production with artwork gate and job code.
* Snapshot immutability and backorder reference propagation.
* Outsourced operations as job-linked purchase orders.
* Relational-first Job Cost Summary: planned (committed option) vs actual
  (moves, work orders, scrap, vendor bills, invoices).
""",
    'author': 'Printing ERP Reference Product',
    'license': 'LGPL-3',
    'depends': ['printing_estimation', 'mrp_account', 'sale_mrp', 'purchase'],
    'data': [
        'security/ir.model.access.csv',
        'data/printing_production_sequences.xml',
        'views/mrp_production_views.xml',
        'views/purchase_order_views.xml',
        'views/printing_production_menus.xml',
        'report/job_ticket_report.xml',
        'report/job_cost_report.xml',
    ],
    'installable': True,
    'assets': {
        'web.assets_backend': [
            'printing_production/static/src/overview/**/*',
        ],
    },
}
