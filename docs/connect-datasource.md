# Connecting the application DB (orchestrator) to Metabase

How to set up the data source: Metabase reads the `orchestrator` DB under the **read-only** role `metabase`.
⛔ The app DB is touched only with the read-only role (see [`../CLAUDE.md`](../CLAUDE.md), never take down the prod DB).

## Prerequisites

1. **Read-only role `metabase`** in the orchestrator DB. On prod it was created BY HAND (the same DDL as in
   the `metabase-db-user` service of the orchestrator repo — `CONNECT`/`USAGE`/`SELECT`, not superuser, timeouts +
   `CONNECTION LIMIT`), NOT by deploying orchestrator from `main`. The password is in `/opt/orchestrator/.env`
   `METABASE_DB_PASSWORD` (reconciled with the one created by hand).
2. **Network:** in prod mode the `metabase` container is joined to the application's external network
   `orchestrator_default` (via `docker-compose.makefile.prod.yaml`) → reaches the app DB at host
   `postgres:5432`. Permanently, not ad hoc.

## Start the stack on prod (co-located, with the application network)

On the application host (api), from `/opt/bi`:
```sh
make up ENV=prod      # nginx-tls :8443 + metabase in the application network
make down             # stop (the metadata volume is kept)
```

## Get the role password (on the application host)
```sh
sudo grep '^METABASE_DB_PASSWORD=' /opt/orchestrator/.env | cut -d= -f2
```

## Open Metabase
From outside (after the firewall is opened): **https://bi.apple-certificate.solutions:8443** → basic-auth →
sign in as the Metabase admin. Or through an SSH tunnel to loopback (before access is opened):
```sh
ssh -N -L 8443:127.0.0.1:8443 ops@api.apple-certificate.solutions
# browser: https://localhost:8443/ (the cert is for the domain → warning on localhost, accept) → basic-auth
```

## Add the source in the UI
⚙ → **Admin settings** → **Databases** → **Add database**:

| Field | Value |
|---|---|
| Database type | **PostgreSQL** |
| Display name | `Orchestrator (prod, read-only)` |
| Host | **`postgres`** |
| Port | **`5432`** |
| Database name | **`orchestrator`** |
| Username | **`metabase`** |
| Password | *(from the step above)* |
| Use SSL | **off** (internal docker network) |

**Save** → Metabase checks the connection and syncs the schema → the tables are available for reading.

## Details
- The role is **read-only** (SELECT). Metabase "Actions"/writeback do not work — normal for analytics.
- `statement_timeout=30s` / `idle_in_transaction_session_timeout=60s` / `lock_timeout=15s` +
  `CONNECTION LIMIT 20` — a heavy/hung query gets cut off by itself and does not eat up the app DB pool (app DB protection).
- Host `postgres` = app DB (network `orchestrator_default`). Metabase's own metadata is separate, in
  `bi-postgres` (network `bi`), do not confuse them.
- ⚠ `MB_SITE_URL` on prod carries `:8443` (without the port Metabase goes to `:443` → 403 from the application's nginx).
