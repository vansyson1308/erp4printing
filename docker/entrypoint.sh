#!/usr/bin/env bash
# Printing ERP Reference Product — container entrypoint.
# Modes:
#   server          start the application (default)
#   bootstrap-demo  initialize/seed the demo database, then exit
#   shell           odoo shell on $ODOO_DB
#   test            run the product test suite, then exit
set -euo pipefail

DB_HOST="${DB_HOST:-db}"
DB_PORT="${DB_PORT:-5432}"
DB_USER="${DB_USER:-odoo}"
DB_PASSWORD="${DB_PASSWORD:-odoo}"
ODOO_DB="${ODOO_DB:-printing_demo}"
ADDONS="--addons-path=addons,custom_addons"
CONN=(--db_host="$DB_HOST" --db_port="$DB_PORT"
      --db_user="$DB_USER" --db_password="$DB_PASSWORD")

wait_for_db() {
    echo "Waiting for PostgreSQL at $DB_HOST:$DB_PORT..."
    for _ in $(seq 1 60); do
        if PGPASSWORD="$DB_PASSWORD" pg_isready -h "$DB_HOST" -p "$DB_PORT" \
                -U "$DB_USER" >/dev/null 2>&1; then
            echo "PostgreSQL is ready."
            return 0
        fi
        sleep 2
    done
    echo "PostgreSQL did not become ready in time." >&2
    exit 1
}

wait_for_db
case "${1:-server}" in
    server)
        exec python odoo-bin -d "$ODOO_DB" "${CONN[@]}" $ADDONS \
            --http-interface=0.0.0.0 --data-dir=/var/lib/odoo
        ;;
    bootstrap-demo)
        python odoo-bin -d "$ODOO_DB" "${CONN[@]}" $ADDONS \
            -i printing_production --stop-after-init \
            --data-dir=/var/lib/odoo --log-level=warn
        python odoo-bin shell -d "$ODOO_DB" "${CONN[@]}" $ADDONS \
            --data-dir=/var/lib/odoo --no-http < scripts/demo_seed.py
        python odoo-bin shell -d "$ODOO_DB" "${CONN[@]}" $ADDONS \
            --data-dir=/var/lib/odoo --no-http < scripts/ui_smoke.py
        ;;
    reset-demo)
        # Deterministic demo reset: drop and rebuild from source. Stop the
        # app service first (it holds connections to the database).
        echo "Dropping $ODOO_DB for a deterministic re-seed..."
        PGPASSWORD="$DB_PASSWORD" dropdb --if-exists -h "$DB_HOST" \
            -p "$DB_PORT" -U "$DB_USER" "$ODOO_DB"
        exec /entrypoint.sh bootstrap-demo
        ;;
    shell)
        exec python odoo-bin shell -d "$ODOO_DB" "${CONN[@]}" $ADDONS \
            --data-dir=/var/lib/odoo --no-http
        ;;
    test)
        exec python odoo-bin -d "${ODOO_DB}_test" "${CONN[@]}" $ADDONS \
            -i printing_production --test-enable \
            --test-tags=printing_engine,printing_flow,printing_production \
            --stop-after-init --data-dir=/var/lib/odoo --log-level=test
        ;;
    *)
        exec "$@"
        ;;
esac
