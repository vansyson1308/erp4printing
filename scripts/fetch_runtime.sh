#!/usr/bin/env bash
# Fetch the pinned open-source ERP runtime for LOCAL DEVELOPMENT.
#
# The supported product/demo runtime is the Docker image (which fetches
# the same pinned commit itself). Use this script only when you want to
# run tests or a dev server directly on the host.
#
# Usage: bash scripts/fetch_runtime.sh
# Result: ./odoo/ ./addons/ ./odoo-bin ./requirements.txt (all gitignored)
set -euo pipefail
cd "$(dirname "$0")/.."

SHA="$(grep '^runtime_commit_sha=' runtime.lock | cut -d= -f2 | tr -d ' \r')"
SRC="$(grep '^runtime_source=' runtime.lock | cut -d= -f2 | tr -d ' \r')"

if [ -f odoo-bin ]; then
    echo "Runtime already present (./odoo-bin). Delete it first to re-fetch."
    exit 0
fi

echo "Fetching runtime ${SHA} from ${SRC} ..."
curl -fL --retry 3 -o runtime.tar.gz "${SRC}/archive/${SHA}.tar.gz"
mkdir -p runtime_tmp
tar -xzf runtime.tar.gz -C runtime_tmp --strip-components=1
mv runtime_tmp/odoo runtime_tmp/addons runtime_tmp/odoo-bin \
   runtime_tmp/requirements.txt ./
rm -rf runtime_tmp runtime.tar.gz
echo "Runtime ready. Install deps with:"
echo "  pip install -r requirements.txt && pip install libsass lxml_html_clean"
