#!/usr/bin/env bash
# Restore a backup made by scripts/backup.sh.
#
# Usage: bash scripts/restore.sh BACKUP_FOLDER [--database NAME] [--confirm NAME]
#   --database NAME  restore into NAME (default: ODOO_DB). Use a new name to
#                    rehearse a restore without touching the live database.
#   --confirm NAME   answer the overwrite question in advance (scripts)
#
# Nothing is deleted. The backup is first loaded beside the live data; only
# when that worked are the two swapped, and the previous database and
# filestore are kept under a "_before_<time>" name.
set -euo pipefail

usage() { sed -n '2,/^set /{/^set /d;s/^# \{0,1\}//;p;}' "$0"; }

SOURCE=""
TARGET=""
CONFIRM=""
while [ $# -gt 0 ]; do
    case "$1" in
        --database) TARGET="${2:?--database needs a value}"; shift 2 ;;
        --confirm) CONFIRM="${2:?--confirm needs a value}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        -*) usage >&2; exit 2 ;;
        *) [ -z "$SOURCE" ] || { usage >&2; exit 2; }
           SOURCE="$1"; shift ;;
    esac
done
[ -n "$SOURCE" ] || { usage >&2; exit 2; }
[ -d "$SOURCE" ] || { echo "ERROR: no such folder: $SOURCE" >&2; exit 1; }
SOURCE="$(cd "$SOURCE" && pwd)"

cd "$(dirname "$0")/.."
. scripts/compose_env.sh
DB_USER="$(setting DB_USER odoo)"
LIVE_DB="$(setting ODOO_DB printing_demo)"
TARGET="${TARGET:-$LIVE_DB}"
check_db_name "$TARGET"
DUMP="$SOURCE/database.dump"
FILES="$SOURCE/filestore.tar.gz"
[ -f "$DUMP" ] && [ -f "$FILES" ] \
    || die "$SOURCE must contain database.dump and filestore.tar.gz"

sql() { in_db psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 -Atqc "$1" < /dev/null; }
db_exists() { [ "$(sql "SELECT 1 FROM pg_database WHERE datname = '$1'")" = 1 ]; }

echo "Checking the backup..."
in_db pg_restore --list < "$DUMP" > /dev/null || die "the dump is not readable"
in_db pg_restore -f /dev/null < "$DUMP" || die "the dump is damaged"
# The archive holds one folder, named after the database it came from.
ENTRIES="$(tar tzf - < "$FILES")" || die "the filestore archive is damaged"
ORIGIN="${ENTRIES%%/*}"
check_db_name "$ORIGIN"

sql "SELECT 1" > /dev/null || die "PostgreSQL does not answer: docker compose up -d db"
REPLACES=no
if db_exists "$TARGET"; then
    REPLACES=yes
    echo
    echo "Database '$TARGET' exists and will be REPLACED by:"
    sed 's/^/    /' "$SOURCE/info.txt" 2>/dev/null || echo "    $SOURCE"
    echo "Everything entered since that backup disappears from the application."
    if [ -z "$CONFIRM" ]; then
        [ -t 0 ] || die "not a terminal: pass --confirm $TARGET to replace it"
        read -r -p "Type the database name to continue: " CONFIRM
    fi
    [ "$CONFIRM" = "$TARGET" ] || die "not confirmed, nothing was changed"
fi

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
STAGING="${TARGET}_restoring_$STAMP"
PREVIOUS="${TARGET}_before_$STAMP"
[ "${#STAGING}" -le 63 ] || die "database name too long to restore safely"

APP_WAS_RUNNING=no
cleanup() {
    echo "Restore FAILED; '$TARGET' was not replaced." >&2
    sql "DROP DATABASE IF EXISTS \"$STAGING\"" || true
    in_filestore rm -rf "$FILESTORE_ROOT/$STAGING" < /dev/null || true
    [ "$APP_WAS_RUNNING" = no ] || docker compose up -d app
}
trap cleanup EXIT

echo "Loading the database..."
# Same options as the runtime uses, or sorting and indexes would differ.
sql "CREATE DATABASE \"$STAGING\" ENCODING 'unicode' LC_COLLATE 'C' TEMPLATE template0"
in_db pg_restore -U "$DB_USER" -d "$STAGING" --no-owner --exit-on-error < "$DUMP"
echo "Loading the filestore..."
in_filestore mkdir -p "$FILESTORE_ROOT/$STAGING" < /dev/null
in_filestore tar xzf - -C "$FILESTORE_ROOT/$STAGING" --strip-components=1 < "$FILES"

if [ "$TARGET" = "$LIVE_DB" ] \
        && docker compose ps --status running --services | grep -qx app; then
    APP_WAS_RUNNING=yes
    echo "Stopping the application..."
    docker compose stop app
fi

echo "Switching over..."
# One transaction: either both databases are renamed or neither is.
SWAP="ALTER DATABASE \"$STAGING\" RENAME TO \"$TARGET\""
if [ "$REPLACES" = yes ]; then
    SWAP="ALTER DATABASE \"$TARGET\" RENAME TO \"$PREVIOUS\"; $SWAP"
fi
sql "BEGIN; $SWAP; COMMIT"
trap - EXIT
in_filestore sh -c 'cd "$1" || exit 1
    if [ -e "$2" ]; then mv "$2" "$4" || exit 1; fi
    mv "$3" "$2"' sh "$FILESTORE_ROOT" "$TARGET" "$STAGING" "$PREVIOUS" \
    < /dev/null \
    || die "the database was switched but the filestore was not. Keep the" \
           "application stopped and rename $FILESTORE_ROOT/$STAGING to" \
           "$TARGET by hand."

if [ "$APP_WAS_RUNNING" = yes ]; then
    docker compose up -d app
fi
echo "Restored $SOURCE into '$TARGET'."
if [ "$REPLACES" = yes ]; then
    echo "The previous data is kept as '$PREVIOUS'. Once the restored system"
    echo "has been checked, free the space with:"
    echo "  docker compose exec db dropdb -U $DB_USER $PREVIOUS"
    echo "  docker compose run --rm --entrypoint rm app -r $FILESTORE_ROOT/$PREVIOUS"
fi
