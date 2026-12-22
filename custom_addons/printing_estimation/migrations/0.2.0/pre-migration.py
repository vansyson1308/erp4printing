# Part of the Printing ERP Reference Product. License: LGPL-3.
"""Upgrade from 0.1: an upgrade never changes a price.

Runs before the new columns exist, so that the ORM does not fill them with
the defaults meant for new companies.
"""
import logging

from odoo.tools import sql

_logger = logging.getLogger(__name__)

# {table: condition "used by another company than its own"}
SHARED = {
    'printing_process_resource': """
        EXISTS (SELECT 1
                  FROM printing_estimate_option choice
                  JOIN printing_estimate estimate
                    ON estimate.id = choice.estimate_id
                 WHERE choice.printing_resource_id = record.id
                   AND estimate.company_id != record.company_id)
        OR EXISTS (SELECT 1
                     FROM printing_estimate_line line
                     JOIN printing_estimate_option choice
                       ON choice.id = line.option_id
                     JOIN printing_estimate estimate
                       ON estimate.id = choice.estimate_id
                    WHERE line.resource_id = record.id
                      AND estimate.company_id != record.company_id)
    """,
    'printing_spec': """
        EXISTS (SELECT 1
                  FROM printing_estimate estimate
             LEFT JOIN sale_order quotation
                    ON quotation.id = estimate.sale_order_id
                 WHERE estimate.spec_id = record.id
                   AND (estimate.company_id != record.company_id
                        OR quotation.company_id != record.company_id))
    """,
}


def migrate(cr, version):
    # Existing companies and estimates keep the arithmetic they were priced
    # with; Settings > Printing switches to counting press forms.
    for table, column in (('res_company', 'printing_count_forms'),
                          ('printing_estimate', 'count_forms')):
        if not sql.column_exists(cr, table, column):
            sql.create_column(cr, table, column, 'bool')
            cr.execute(f'UPDATE "{table}" SET "{column}" = false')

    # 0.1 used the numbers of a rate card as company currency whatever its
    # (hidden) currency field said. Now rates are converted: align the field
    # with how the numbers were used.
    cr.execute("""
        UPDATE printing_process_resource resource
           SET currency_id = company.currency_id
          FROM res_company company
         WHERE company.id = COALESCE(resource.company_id,
                                     (SELECT MIN(id) FROM res_company))
           AND resource.currency_id != company.currency_id
     RETURNING resource.id
    """)
    aligned = [row[0] for row in cr.fetchall()]
    if aligned:
        _logger.warning(
            "Rate cards of printing.process.resource %s were labelled with "
            "another currency than they were used in; the label now is the "
            "company currency, the numbers are unchanged.", aligned)

    # 0.1 let every company use every rate card and specification. Now a
    # company only sees its own and the shared ones, so what was used by
    # another company becomes shared. After the currency step, which needs
    # to know the owner.
    for table, used_elsewhere in SHARED.items():
        cr.execute(f"""
            UPDATE "{table}" record SET company_id = NULL
             WHERE company_id IS NOT NULL AND ({used_elsewhere})
         RETURNING id
        """)
        shared = sorted(row[0] for row in cr.fetchall())
        if shared:
            _logger.warning(
                "%s %s were used by more than one company and are now shared "
                "by all of them. Set the company again to restrict one.",
                table, shared)
