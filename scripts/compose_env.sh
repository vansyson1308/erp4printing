# Shared by backup.sh and restore.sh; sourced, not executed.
# shellcheck shell=bash

# Git Bash on Windows rewrites /container/paths unless told not to.
export MSYS_NO_PATHCONV=1

FILESTORE_ROOT=/var/lib/odoo/filestore

die() {
    echo "ERROR: $*" >&2
    exit 1
}

# Same precedence as Docker Compose: environment, then .env, then default.
setting() {  # setting <NAME> <default>
    local value="${!1:-}"
    if [ -z "$value" ] && [ -f .env ]; then
        value="$(sed -n "s/^$1=//p" .env | tail -n 1 \
                 | sed 's/[[:space:]]*#.*//' | tr -d '\r')"
        value="${value%\"}"; value="${value#\"}"
        value="${value%\'}"; value="${value#\'}"
    fi
    echo "${value:-$2}"
}

# Names end up in paths and SQL; these are the only characters the runtime
# itself accepts in a database name.
check_db_name() {
    [[ "$1" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] \
        || die "'$1' is not a valid database name"
}

in_db() {
    docker compose exec -T db "$@"
}

# Runs next to the filestore volume whether or not the app is up. The
# image's own entrypoint is bypassed: it prints to stdout, which would end
# up inside the archive.
in_filestore() {
    docker compose run --rm --no-deps -T --entrypoint "$1" app "${@:2}"
}
