# Deployment & Operations

Scope: enough to run the reference product reliably. This is not
enterprise DevOps.

## Topology

`docker-compose.yml`: PostgreSQL 16 (named volume `pgdata`, healthcheck)
+ application container built from this source tree (filestore volume
`odoo-data`, waits for DB readiness, binds 127.0.0.1 by default).

## Production differences (vs demo defaults)

1. **Settings.** Copy `.env.example` to `.env`. Choose a new `DB_PASSWORD`
   before the first start (PostgreSQL only reads it when the volume is
   created) and an `ODOO_DB` name without the word `demo`: the demo modes
   refuse to run on such a database.
2. **Database without demo data.**

   ```bash
   docker compose build
   docker compose up -d db
   docker compose run --rm app init
   docker compose up -d app
   ```

   A new database has the login `admin` / `admin`. Change it at
   `http://127.0.0.1:8069` before anyone else can reach the server.
3. **HTTPS.** Do not expose port 8069. Put a TLS reverse proxy in front,
   set `PROXY_MODE=true`, and see below.
4. **Backups.** Schedule them before go-live, and rehearse one restore.

Always on, nothing to configure:

- The database manager is off and only `ODOO_DB` is served. (The runtime
  limits itself to the database it was started with, so no extra database
  filter is needed.)
- The master password is never the runtime's default. Unless you set
  `MASTER_PASSWORD`, it is random and unknown to everybody, which is fine
  while the database manager is off.
- Both containers start again after a crash or a reboot, and their logs are
  limited to 50 MB each.

### Reverse proxy

`PROXY_MODE=true` makes the application believe the `X-Forwarded-*`
headers. Use it only when every request comes through the proxy. For nginx:

```nginx
map $http_upgrade $connection_upgrade {   # outside the server block
    default upgrade;
    ''      close;
}

location / {
    proxy_pass http://127.0.0.1:8069;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $connection_upgrade;
    proxy_set_header X-Forwarded-Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_read_timeout 720s;
    client_max_body_size 200m;
}
```

### More users: worker processes

The default is one multi-threaded process, enough for a small team. For
more, set `WORKERS` (rule of thumb: at most CPU cores × 2, and about
350 MB of memory each). Live updates then move to a second port, 8072, so:

- publish it in `docker-compose.override.yml`:

  ```yaml
  services:
    app:
      ports:
        - "127.0.0.1:8072:8072"
  ```

- and add a `location /websocket` to the proxy, identical to the one above
  but with `proxy_pass http://127.0.0.1:8072;`.

`LIMIT_MEMORY_SOFT`, `LIMIT_MEMORY_HARD` (bytes), `LIMIT_TIME_CPU`,
`LIMIT_TIME_REAL` (seconds) and `MAX_CRON_THREADS` are passed through when
set; empty means the runtime's default.

## Data locations

- Database: `pgdata` volume (PostgreSQL 16).
- Filestore (attachments, assets): `odoo-data` volume
  (`/var/lib/odoo/filestore/<db>`). Sessions live in the same data dir.

## Backup / restore

```bash
bash scripts/backup.sh                              # into ./backups
bash scripts/backup.sh --dir /mnt/nas/prentiq --keep 30
```

Database and filestore always belong together, so one backup is one folder
`<database>-<UTC time>` with both and an `info.txt`. The application keeps
running. The script reads the whole backup once before it gives the folder
its final name; a folder ending in `.partial` was interrupted and is
worthless. `--keep N` removes older backups of the same database, and only
after the new one succeeded.

Every night at 01:30, with `crontab -e`:

```cron
30 1 * * * cd /opt/erp4printing && bash scripts/backup.sh --dir /mnt/nas/prentiq --keep 30 >> /var/log/prentiq-backup.log 2>&1
```

Keep a copy on another machine, look at the log now and then, and store
`.env` separately: it is not part of the backup.

```bash
# Rehearsal: into a new database, the live one is not touched
bash scripts/restore.sh backups/<folder> --database restore_check

# For real: asks you to type the database name
bash scripts/restore.sh backups/<folder>
```

A restore loads the backup beside the live data first and switches only when
that worked. The application is stopped just for the switch. The replaced
database and filestore are kept as `<database>_before_<time>`, and the
script prints the commands that remove them. It therefore needs free space
for a second copy.

A restored copy still knows the real customers and mail servers. Before you
start an application on it, make it harmless:
`docker compose run --rm app python odoo-bin neutralize -d restore_check`.

> Backups made with the older manual commands (`backup.dump`,
> `filestore.tgz`) hold the filestore of all databases and cannot be used
> with `restore.sh`; restore them with `pg_restore` and `tar` by hand.

## Updates

1. `bash scripts/backup.sh`.
2. Pull the product branch (upstream sync policy:
   [ARCHITECTURE.md](ARCHITECTURE.md) §Upstream update strategy), then
   `docker compose build app`.
3. Staging first: on another machine, or with another `ODOO_DB`, restore
   the latest backup, neutralize it, run `docker compose run --rm app test`
   and `docker compose run --rm app upgrade`, and check the screens.
4. Production, during a window:

   ```bash
   docker compose stop app
   docker compose run --rm app upgrade
   docker compose up -d app
   ```

If the upgrade fails, go back to the previous commit, build again and
restore the backup from step 1.

## Logs & health

- App logs: `docker compose logs -f app` (Odoo standard logging).
- Health of both containers: `docker compose ps` shows `healthy`. The
  application's check calls `/web/health?db_server_status=1`, which also
  proves that it reaches PostgreSQL. External monitoring can use the same
  address.

## Troubleshooting quick hits

| Symptom | Likely cause |
|---|---|
| Blank web page, assets 200 | stale asset bundles after a dependency change → delete `ir.attachment` rows with url like `/web/assets/%`, restart |
| "No feasible production route" on estimates | missing/incompatible process resources — check constraints vs material sheet sizes |
| Tests “0 tests” | missing `--test-enable` (Odoo 19 requires it in addition to `--test-tags`) |
| No demo data | expected after `init`; the demo company comes from `bootstrap-demo` / `reset-demo` |
| Work orders not visible | `mrp.group_mrp_routings` not enabled for users |
