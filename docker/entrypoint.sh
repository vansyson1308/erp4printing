#!/usr/bin/env bash
# Printing ERP Reference Product — container entrypoint.
# Modes:
#   server          start the application (default)
#   init            create $ODOO_DB with the Prentiq addons, no demo data
#   upgrade         apply a new product version to $ODOO_DB
#   bootstrap-demo  initialize/seed the demo database, then exit
#   reset-demo      drop $ODOO_DB, then bootstrap-demo
#   shell           odoo shell on $ODOO_DB
#   test            run the product test suite on ${ODOO_DB}_selftest, then exit
# Anything else is executed as a command with the same settings, e.g.
#   docker compose run --rm app python odoo-bin neutralize -d <copy>
set -euo pipefail

ODOO_DB="${ODOO_DB:-printing_demo}"

# Settings go through the environment, which both the runtime and the
# PostgreSQL client tools read natively. Passwords therefore never appear
# on a command line, where any process on the host can read them.
export PGHOST="${DB_HOST:-db}"
export PGPORT="${DB_PORT:-5432}"
export PGUSER="${DB_USER:-odoo}"
export PGPASSWORD="${DB_PASSWORD:-}"  # set by docker-compose.yml
export ODOO_ADDONS_PATH="addons,custom_addons"
export ODOO_DATA_DIR="${ODOO_DATA_DIR:-/var/lib/odoo}"

wait_for_db() {
    echo "Waiting for PostgreSQL at $PGHOST:$PGPORT..."
    for _ in $(seq 1 60); do
        if pg_isready >/dev/null 2>&1; then
            echo "PostgreSQL is ready."
            return 0
        fi
        sleep 2
    done
    echo "PostgreSQL did not become ready in time." >&2
    exit 1
}

# The runtime's built-in master password is "admin". It guards creating,
# dropping and downloading whole databases, so it is never left in place;
# without a value from the operator nobody knows it.
set_master_password() {
    if [ -z "${MASTER_PASSWORD:-}" ] || [ "$MASTER_PASSWORD" = admin ]; then
        MASTER_PASSWORD="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
    fi
    export ODOO_ADMIN_PASSWD="$MASTER_PASSWORD"
}

# The demo modes rename the company, reset taxes and create users with
# public passwords; reset-demo also drops the database.
require_demo_db() {
    case "$ODOO_DB" in
        *demo*) return 0 ;;
    esac
    if [ "${CONFIRM_DEMO_DB:-}" != "$ODOO_DB" ]; then
        echo "Refusing '$1' on database '$ODOO_DB': its name does not contain" \
             "'demo'. If its data may be destroyed, set" \
             "CONFIRM_DEMO_DB=$ODOO_DB." >&2
        exit 1
    fi
}

# The default database is called printing_demo, so a shop may have started
# real work in it. Staff accounts other than the demo ones are the sign.
require_no_real_staff() {
    local staff
    staff="$(psql -d "$ODOO_DB" -Atc \
        "SELECT count(*) FROM res_users WHERE active AND NOT share AND login
         NOT IN ('admin', '__system__', 'minh.nguyen', 'lan.tran',
                 'quang.pham')" 2>/dev/null || echo 0)"
    if [ "${staff:-0}" -gt 0 ] && [ "${CONFIRM_DEMO_DB:-}" != "$ODOO_DB" ]; then
        echo "Refusing to reset '$ODOO_DB': it has $staff staff account(s)" \
             "that the demo did not create. If its data may be destroyed," \
             "set CONFIRM_DEMO_DB=$ODOO_DB." >&2
        exit 1
    fi
}

bootstrap_demo() {
    python odoo-bin -d "$ODOO_DB" -i printing_production \
        --stop-after-init --log-level=warn
    python odoo-bin shell -d "$ODOO_DB" --no-http < scripts/demo_seed.py
    python odoo-bin shell -d "$ODOO_DB" --no-http < scripts/ui_smoke.py
}

run_server() {
    local options=(-d "$ODOO_DB" --http-interface=0.0.0.0)
    # Also closes /web/database/* and the matching RPC service. With the
    # list disabled, -d above is the only database this server will open.
    options+=(--no-database-list)
    case "${PROXY_MODE:-false}" in
        1|true|yes|on) options+=(--proxy-mode) ;;
    esac
    local pair
    for pair in \
            "workers=${WORKERS:-}" \
            "max-cron-threads=${MAX_CRON_THREADS:-}" \
            "limit-memory-soft=${LIMIT_MEMORY_SOFT:-}" \
            "limit-memory-hard=${LIMIT_MEMORY_HARD:-}" \
            "limit-time-cpu=${LIMIT_TIME_CPU:-}" \
            "limit-time-real=${LIMIT_TIME_REAL:-}"; do
        # Unset means the runtime's own default.
        if [ -n "${pair#*=}" ]; then
            options+=("--$pair")
        fi
    done
    exec python odoo-bin "${options[@]}"
}

wait_for_db
set_master_password
case "${1:-server}" in
    server)
        run_server
        ;;
    init)
        python odoo-bin -d "$ODOO_DB" -i printing_production \
            --stop-after-init --log-level=warn
        echo "$ODOO_DB is ready. Change the admin password before sharing it."
        ;;
    upgrade)
        python odoo-bin -d "$ODOO_DB" \
            -u printing_core,printing_estimation,printing_production \
            --stop-after-init --log-level=warn
        echo "$ODOO_DB upgraded."
        ;;
    bootstrap-demo)
        require_demo_db "$1"
        bootstrap_demo
        ;;
    reset-demo)
        # Deterministic demo reset: drop and rebuild from source. Stop the
        # app service first (it holds connections to the database).
        require_demo_db "$1"
        require_no_real_staff
        echo "Dropping $ODOO_DB for a deterministic re-seed..."
        dropdb --if-exists "$ODOO_DB"
        rm -rf "${ODOO_DATA_DIR:?}/filestore/${ODOO_DB:?}"
        bootstrap_demo
        ;;
    shell)
        exec python odoo-bin shell -d "$ODOO_DB" --no-http
        ;;
    test)
        # A leftover database would skip the at-install tests.
        # The suffix is unusual on purpose: "<db>_test" may be a shop's own
        # rehearsal copy.
        dropdb --if-exists "${ODOO_DB}_selftest"
        exec python odoo-bin -d "${ODOO_DB}_selftest" \
            -i printing_core,printing_estimation,printing_production \
            --test-enable \
            --test-tags=/printing_core,/printing_estimation,/printing_production \
            --stop-after-init --log-level="${TEST_LOG_LEVEL:-test}" \
            --log-handler=odoo.tests.result:INFO
        ;;
    *)
        exec "$@"
        ;;
esac
