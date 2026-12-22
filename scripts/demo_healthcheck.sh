#!/usr/bin/env bash
# Prentiq demo health check — run BEFORE any client demo.
#
# Verifies the presentation runtime at http://127.0.0.1:8069 is the Docker
# app service (the only runtime with the patched wkhtmltopdf), the database
# answers, and a REAL quotation PDF can be generated end-to-end. A host
# `python odoo-bin` process has no wkhtmltopdf and silently falls back to
# HTML reports — this check exists so that can never reach a client demo.
#
# Usage: bash scripts/demo_healthcheck.sh
set -uo pipefail
cd "$(dirname "$0")/.."

BASE_URL="${PRENTIQ_URL:-http://127.0.0.1:8069}"
DB_NAME="${ODOO_DB:-printing_demo}"
FAILURES=0

check() {  # check <label> <ok:0|1> [detail]
    if [ "$2" -eq 0 ]; then
        echo "[health] OK   $1 ${3:-}"
    else
        echo "[health] FAIL $1 ${3:-}"
        FAILURES=$((FAILURES + 1))
    fi
}

# 1. App answers over HTTP. (Write body to a temp file, not /dev/null —
# Windows curl under Git-Bash cannot open /dev/null when MSYS path
# conversion is disabled.)
HTTP_BODY="${TMPDIR:-/tmp}/prentiq_health_login.html"
HTTP_CODE=000
for _ in $(seq 1 45); do   # the app needs a moment after "up -d"
    HTTP_CODE=$(curl -s -o "$HTTP_BODY" -w "%{http_code}" "$BASE_URL/web/login") && [ "$HTTP_CODE" = 200 ] && break
    sleep 2
done
rm -f "$HTTP_BODY"
[ "$HTTP_CODE" = "200" ]; check "app HTTP 200 at $BASE_URL" $? "(got $HTTP_CODE)"

# 2. The app service container is running (the supported presentation runtime).
docker compose ps --status running app 2>/dev/null | grep -q app
check "docker compose app service running" $?

# 3. Patched wkhtmltopdf inside the runtime that serves the page.
WK_VERSION=$(docker compose exec -T app wkhtmltopdf --version 2>/dev/null || true)
echo "$WK_VERSION" | grep -q "with patched qt"
check "patched-Qt wkhtmltopdf in app runtime" $? "($WK_VERSION)"

# 4. Database reachable.
docker compose exec -T db pg_isready -U "${DB_USER:-odoo}" >/dev/null 2>&1
check "postgres ready" $?

# 5. End-to-end: authenticate as the demo presenter and download a real
#    quotation PDF (fails on the HTML fallback or a missing binary).
#    Runs inside the app container, so the host needs no Python.
PDF_RESULT=$(docker compose exec -T app python - http://127.0.0.1:8069 "$DB_NAME" <<'PY'
import json
import sys

import requests

base, db = sys.argv[1], sys.argv[2]
session = requests.Session()
auth = session.post(f"{base}/web/session/authenticate", json={
    "jsonrpc": "2.0",
    "params": {"db": db, "login": "lan.tran", "password": "prentiq"},
}, timeout=30).json()
if not auth.get("result", {}).get("uid"):
    print("FAIL auth")
    sys.exit(0)
orders = session.post(f"{base}/web/dataset/call_kw", json={
    "jsonrpc": "2.0",
    "params": {"model": "sale.order", "method": "search",
               "args": [[]], "kwargs": {"limit": 1}},
}, timeout=30).json().get("result") or []
if not orders:
    print("FAIL no sale order")
    sys.exit(0)
report = session.get(
    f"{base}/report/pdf/sale.report_saleorder/{orders[0]}", timeout=120)
content_type = report.headers.get("Content-Type", "")
if report.status_code != 200 or "application/pdf" not in content_type:
    print(f"FAIL content-type={content_type} status={report.status_code}")
    sys.exit(0)
if not report.content.startswith(b"%PDF-"):
    print("FAIL not a PDF signature")
    sys.exit(0)
print(f"OK {len(report.content)} bytes, {content_type}")
PY
)
echo "$PDF_RESULT" | grep -q "^OK"
check "real quotation PDF over HTTP" $? "($PDF_RESULT)"

echo "[health] ---"
if [ "$FAILURES" -eq 0 ]; then
    echo "[health] PASSED — demo environment ready."
else
    echo "[health] FAILED ($FAILURES) — do NOT demo until fixed."
    echo "[health] Presentation runtime must be: docker compose up -d"
    exit 1
fi
