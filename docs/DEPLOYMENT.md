# Deployment & Operations

Scope: enough to run the reference product reliably. This is not
enterprise DevOps.

## Topology

`docker-compose.yml`: PostgreSQL 16 (named volume `pgdata`, healthcheck)
+ application container built from this source tree (filestore volume
`odoo-data`, waits for DB readiness, binds 127.0.0.1 by default).

## Production differences (vs demo defaults)

- Change every credential from `.env.example`; set a strong Odoo admin
  password; do not expose 8069 directly — front with a TLS reverse proxy
  (then set `APP_BIND=0.0.0.0` only on an internal network).
- Create the production DB **without** demo data (omit `--with-demo`;
  do not run `demo_seed.py`).
- Disable the database manager exposure by setting a `--db-filter` /
  list_db=False in a mounted odoo.conf (adaptation-time hardening).
- Schedule backups (below) before go-live.

## Data locations

- Database: `pgdata` volume (PostgreSQL 16).
- Filestore (attachments, assets): `odoo-data` volume
  (`/var/lib/odoo/filestore/<db>`). Sessions live in the same data dir.

## Backup / restore

```bash
# Backup (DB + filestore) — drill-verified commands
docker compose exec db pg_dump -U odoo -Fc printing_demo > backup.dump
docker compose exec app tar czf - -C /var/lib/odoo filestore > filestore.tgz

# Restore
docker compose exec -T db pg_restore -U odoo -d printing_demo --clean < backup.dump
docker compose exec -T app tar xzf - -C /var/lib/odoo < filestore.tgz
```

> Windows/Git-Bash note: prefix container paths with a double slash
> (`-C //var/lib/odoo`) to prevent MSYS path mangling.

Restore DB and filestore together — attachments are content-addressed.

## Updates

1. Pull the product branch (upstream sync policy:
   [ARCHITECTURE.md](ARCHITECTURE.md) §Upstream update strategy).
2. `docker compose build app`.
3. Staging first: restore latest backup, run
   `docker compose run --rm app test` and the UI smoke, then
   `python odoo-bin -u printing_core,printing_estimation,printing_production`
   against staging, verify, then repeat on production during a window.

## Logs & health

- App logs: `docker compose logs -f app` (Odoo standard logging).
- DB health: the compose healthcheck (`pg_isready`).
- App liveness: HTTP 200 on `/web/login`; `/web/health` is available on
  Odoo 19 for probes.

## Troubleshooting quick hits

| Symptom | Likely cause |
|---|---|
| Blank web page, assets 200 | stale asset bundles after a dependency change → delete `ir.attachment` rows with url like `/web/assets/%`, restart |
| "No feasible production route" on estimates | missing/incompatible process resources — check constraints vs material sheet sizes |
| Tests “0 tests” | missing `--test-enable` (Odoo 19 requires it in addition to `--test-tags`) |
| No demo data | database was created without `--with-demo` |
| Work orders not visible | `mrp.group_mrp_routings` not enabled for users |
