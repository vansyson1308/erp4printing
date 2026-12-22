#!/usr/bin/env bash
# Back up one database together with its filestore.
#
# Usage: bash scripts/backup.sh [--dir DIR] [--keep N]
#   --dir DIR   where backups are stored (default: ./backups)
#   --keep N    after a successful backup keep only the newest N of this
#               database (default: keep all)
#
# Works while the application is running. Creates
#   DIR/<database>-<UTC time>/{database.dump,filestore.tar.gz,info.txt}
# A backup that fails its own check is never given that name.
set -euo pipefail

usage() { sed -n '2,/^set /{/^set /d;s/^# \{0,1\}//;p;}' "$0"; }

BACKUP_DIR=""
KEEP=0
while [ $# -gt 0 ]; do
    case "$1" in
        --dir) BACKUP_DIR="${2:?--dir needs a value}"; shift 2 ;;
        --keep) KEEP="${2:?--keep needs a value}"; shift 2 ;;
        -h|--help) usage; exit 0 ;;
        *) usage >&2; exit 2 ;;
    esac
done
case "$KEEP" in *[!0-9]*) echo "--keep needs a number" >&2; exit 2 ;; esac
if [ -n "$BACKUP_DIR" ]; then
    mkdir -p "$BACKUP_DIR"
    BACKUP_DIR="$(cd "$BACKUP_DIR" && pwd)"
fi

cd "$(dirname "$0")/.."
. scripts/compose_env.sh
BACKUP_DIR="${BACKUP_DIR:-$PWD/backups}"
DB_USER="$(setting DB_USER odoo)"
ODOO_DB="$(setting ODOO_DB printing_demo)"
check_db_name "$ODOO_DB"

# Customer data: readable by the person who ran the backup only.
umask 077
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
FINAL="$BACKUP_DIR/$ODOO_DB-$STAMP"
WORK="$FINAL.partial"
mkdir -p "$BACKUP_DIR"
mkdir "$WORK"
trap 'rm -rf "$WORK"' EXIT

# Database first: attachments are only ever added while the application
# runs, so the later filestore copy holds every file the dump refers to.
echo "Dumping database $ODOO_DB..."
in_db pg_dump -U "$DB_USER" -Fc "$ODOO_DB" > "$WORK/database.dump" \
    || die "pg_dump failed"

echo "Archiving filestore..."
status=0
in_filestore tar czf - -C "$FILESTORE_ROOT" "$ODOO_DB" \
    > "$WORK/filestore.tar.gz" || status=$?
# tar reports 1 when a file changed while being read, which is normal on a
# running system. A broken archive is caught by the check below.
[ "$status" -le 1 ] || die "archiving the filestore failed ($status)"

echo "Checking the backup..."
# --list proves the table of contents; the second pass reads every data
# block, because a truncated dump still has a valid table of contents.
TABLES="$(in_db pg_restore --list < "$WORK/database.dump" \
          | grep -c ' TABLE DATA ')" || die "the dump is not readable"
in_db pg_restore -f /dev/null < "$WORK/database.dump" \
    || die "the dump is damaged"
FILES="$(tar tzf - < "$WORK/filestore.tar.gz" | grep -vc '/$' || true)"
tar tzf - < "$WORK/filestore.tar.gz" > /dev/null \
    || die "the filestore archive is damaged"

{
    echo "database=$ODOO_DB"
    echo "created_utc=$STAMP"
    echo "tables=$TABLES"
    echo "files=$FILES"
    echo "prentiq_commit=$(git rev-parse HEAD 2>/dev/null || echo unknown)"
    grep '^runtime_commit_sha=' runtime.lock | tr -d '\r'
} > "$WORK/info.txt"
mv "$WORK" "$FINAL"
trap - EXIT
echo "Backup complete: $FINAL ($TABLES tables, $FILES files)"

if [ "$KEEP" -gt 0 ]; then
    # The names sort by time. Only complete backups of this very database
    # match the pattern.
    D='[0-9][0-9]'
    backups=("$BACKUP_DIR/$ODOO_DB"-$D$D$D${D}T$D$D${D}Z)
    for ((i = 0; i < ${#backups[@]} - KEEP; i++)); do
        echo "Removing old backup ${backups[i]}"
        rm -rf "${backups[i]}"
    done
fi
