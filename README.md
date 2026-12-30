# bi

Analytics for the `orchestrator` application through **Metabase**. A self-contained docker-compose stack:
Metabase + a separate Postgres for its metadata + (on prod) nginx with TLS and basic-auth. Deployed
next to the application on the host `api.apple-certificate.solutions`; served externally at
`https://bi.apple-certificate.solutions:8443`.

The architecture and the ⛔ hard constraint "never take down the application's prod DB in any way" are in
[`CLAUDE.md`](CLAUDE.md); tasks are in [`plans/plan.md`](plans/plan.md).


## Modes

The stack runs in one of two modes, picked by the `ENV` variable (default `local`).
The modes differ only in the set of compose files: the base `docker-compose.makefile.yaml` + the override
`docker-compose.makefile.<env>.yaml`. Files with the `.makefile.` infix run ONLY via `make`
(docker does not auto-detect them — an accidental `docker compose up` in the directory starts nothing).

| `ENV`   | What starts | Entry | app DB |
|---------|-------------|-------|--------|
| `local` | metabase + bi-postgres | metabase directly on `127.0.0.1:${BI_LOCAL_PORT}` (no nginx/basic-auth) | none |
| `prod`  | + nginx-tls (TLS `:8443`, basic-auth) | `https://<domain>:8443` through basic-auth | read-only role `metabase` |


## Environment variables

Secrets are in `.env` (git-ignored; copy from `.env.example`). Everything else is defaults in
`docker-compose.makefile*.yaml`; override there or through the environment, not in `.env`.

### Secrets (`.env`)

| Variable | When needed | Description |
|---|---|---|
| `MB_DB_PASS` | always | Password of the metadata DB (`bi-postgres`). This is NOT the app DB password. |
| `BI_BACKUP_ENCRYPT_PASSWORD` | for `backup`/`restore` | Encryption key of the metadata dump (AES-256). |
| `SPACESHIP_API_KEY` / `SPACESHIP_API_SECRET` | for `ENV=prod` | Spaceship API keys — cert issue via DNS-01. |
| `METABASE_BASE_URL` / `METABASE_BASIC_USERNAME` / `METABASE_BASIC_PASSWORD` / `METABASE_API_KEY` | for `./mbc` | `mbc` connection data for the live instance — see [Metabase as code](#metabase-as-code) below. |

### Config (defaults in compose)

| Variable | Default | Description |
|---|---|---|
| `ENV` | `local` | Run mode (`local` \| `prod`). |
| `BI_LOCAL_PORT` | `3000` | Loopback port of metabase in local mode. |
| `BI_HTTPS_PORT` | `8443` | Host port of nginx-tls on prod. |
| `BI_DOMAIN` | `bi.apple-certificate.solutions` | Cert domain (prod, DNS-01). |
| `MB_SITE_URL` | per mode | Metabase URL. ⚠ On prod it MUST carry `:8443` (without the port Metabase goes to `:443` → 403 from the application's nginx). |
| `MB_PROMETHEUS_SERVER_PORT` | `8282` | Port of Metabase's built-in Prometheus endpoint inside the container (not published outside; on prod nginx proxies it at `/metrics` for the monitor only). |
| `STAGING` | `0` | `1` = staging-ACME (cert test without rate limits). |
| `METABASE_TAG` / `POSTGRES_TAG` / `NGINX_CERTBOT_BASE_TAG` | pinned | Image tags. |
| `METABASE_MEM_LIMIT` / `METABASE_XMX` | `2048M` / `1g` | Container memory limit + Metabase JVM heap. |

The full list is in `.env.example` and the headers of `docker-compose.makefile*.yaml`.


## make up

Starts the stack in dependency order (`bi-postgres` → `metabase` → on prod `nginx-tls`), waiting for each
service to be healthy. The mode is set by `ENV`. Before the start `preflight` checks that the required
variables/files are in place (for prod — Spaceship creds and `nginx/creds.htpasswd`).

```bash
make up                 # local: metabase on 127.0.0.1:3000, no nginx
make up ENV=prod        # prod: nginx-tls :8443 + app DB (renders the cert config before the start)
```

Layers can be started separately: `make up-bi-postgres`, `make up-metabase`,
`make up-nginx-tls` (each pulls the previous ones).


## make build

Builds the `nginx-tls` image (nginx-certbot + Spaceship DNS-01 plugin) — separately from the start. Metabase
and Postgres are stock images and are not built.

```bash
make build
```


## make htpasswd

Adds/changes a basic-auth user for the prod nginx (`nginx/creds.htpasswd`). The password is asked
HIDDEN (does not get into history/ps/argv), the other users are kept. nginx re-reads the file on
every request — no reload needed.

```bash
make htpasswd USER=admin
```


## make backup / make restore

Encrypted (AES-256) dump and restore of the Metabase metadata DB (`bi-postgres`). Needs
`BI_BACKUP_ENCRYPT_PASSWORD` in `.env`.

```bash
make backup                                    # -> backups/metabase_db_<ts>.dump.enc
make restore FILE=metabase_db_<ts>.dump.enc    # ⚠ DESTRUCTIVE: overwrites the current metadata
```


## Other

| Target | Description |
|---|---|
| `make config` | Render the final compose (`ENV=local` \| `prod`). |
| `make down` | Stop and remove containers (the metadata volume is kept). |
| `make destroy` | ⚠ DESTRUCTIVE: `down` + removal of the `bi-pgdata` volume — Metabase data is lost. |

The data source connection (app DB `orchestrator` under the read-only role `metabase`) is configured in the UI —
[`docs/connect-datasource.md`](docs/connect-datasource.md). ⛔ app DB — read-only only.

`.env`, `nginx/creds.htpasswd`, `nginx/spaceship.ini`, `backups/`, `pgdata/` are in `.gitignore`
and are not committed to git.


## Metabase as code

Dashboards and questions on the instance are managed as code: YAML under `collections/`, `cards/` and
`dashboards/` is the source of truth, the `./mbc` tool syncs it with the live Metabase (v0.60.7 OSS)
through the HTTP API directly (Basic auth + API key, behind nginx).

```bash
./mbc validate   # offline YAML check, exit 0/1
./mbc diff       # compare with the live instance, exit 0=no changes / 2=drift / 1=error
./mbc apply --yes   # apply the files to the instance
```

Or through the Makefile: `make mbc-validate`, `make mbc-diff`, `make mbc-test`.

Details — commands, safety guarantees, renaming of logical keys, known
limitations — are in [`docs/metabase-as-code.md`](docs/metabase-as-code.md).
