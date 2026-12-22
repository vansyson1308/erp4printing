# Installation

## A. Docker — THE presentation/demo/client runtime

Prerequisites: Docker with Compose v2.

> **Client demos and PDF output MUST run through the Docker app service.**
> It is the only runtime that ships the patched-Qt wkhtmltopdf; a host
> `python odoo-bin` process (section B) has no wkhtmltopdf, so every
> Print action silently falls back to an HTML page instead of a real PDF.

```bash
git clone <product-repo> prentiq && cd prentiq
cp .env.example .env            # adjust credentials for anything non-local
docker compose up -d db
docker compose build app
docker compose run --rm app bootstrap-demo   # init DB + demo + smoke test
docker compose up -d app
bash scripts/demo_healthcheck.sh             # HTTP + wkhtmltopdf + real PDF
```

Open http://127.0.0.1:8069 and log in with the demo credentials
`admin` / `admin` (**development/demo only — change immediately for any
shared environment**).

Other container modes:

```bash
docker compose run --rm app init        # install without any demo data
docker compose run --rm app upgrade     # apply a new product version
docker compose run --rm app test        # full product test suite
docker compose run --rm app shell       # odoo shell on the demo DB
# Deterministic demo reset (drop + re-seed + smoke), then restart:
docker compose stop app
docker compose run --rm app reset-demo
docker compose up -d app
```

## B. Local development (no app container) — NOT for demos

The runtime is not committed to this repository; fetch the pinned commit
first (see `runtime.lock`):

```bash
# 1. Runtime (creates ./odoo ./addons ./odoo-bin ./requirements.txt, gitignored)
bash scripts/fetch_runtime.sh

# 2. Python dependencies (Python 3.10–3.13)
pip install -r requirements.txt
pip install libsass lxml_html_clean

# 3. Database — any local PostgreSQL 16 with a dev role, e.g.:
docker run -d --name prentiq-dev-pg -p 127.0.0.1:5432:5432   -e POSTGRES_USER=odoo -e POSTGRES_PASSWORD=odoo postgres:16

# 4. Dev server (development only — host reports fall back to HTML,
#    the patched wkhtmltopdf lives in the Docker image)
python odoo-bin -d prentiq_dev --addons-path=addons,custom_addons   --db_host=127.0.0.1 --db_user=odoo --db_password=odoo   --http-interface=127.0.0.1 -i printing_production
```

For sales demos always use the Docker runtime (section A) — it is the
only supported presentation environment.

## C. Verifying an installation

```bash
# Without Docker, runtime or database (seconds):
python3 scripts/check_repo.py
python3 scripts/check_translations.py   # after a text changed: add --update, then fill vi.po
python3 scripts/run_engine_tests.py

# Full product test suite in the container (fresh test DB):
docker compose run --rm app test

# Headless UI smoke on the demo DB:
docker compose run --rm -T app shell < scripts/ui_smoke.py

# Demo environment health (HTTP + PDF engine + real quotation PDF):
bash scripts/demo_healthcheck.sh
```

Notes (Odoo 19): tests run only with `--test-enable` (`--test-tags` alone
selects nothing). The demo bootstrap deliberately installs **without**
Odoo's global demo data — the seed script loads the Prentiq reference
data itself, which keeps the database free of demo journal entries so the
company can be configured as VND from the start.

Production-hardening differences are documented in
[DEPLOYMENT.md](DEPLOYMENT.md).
