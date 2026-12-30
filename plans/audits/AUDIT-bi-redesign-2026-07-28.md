# AUDIT — BI stack redesign (compose-split + Makefile + scripts)

> **INDEPENDENT EXTERNAL REPORT. SNAPSHOT as of 2026-07-28. NOT EDITED.**
> The auditor is a clean agent that took no part in the change. Scope: the uncommitted
> redesign of `/home/seranton/bi` (compose-split base/local/prod, rewritten Makefile,
> 5 scripts in `scripts/`, shortened `.env`). Prod currently runs the OLD structure.
> Verification — read-only + client-side `make config` / `make -n` / `docker compose config`.
> Prod docker was not queried (no context/SSH from the runner) — see "Unverified".

## Verdict

The redesign mechanics are **correct and safe for prod data**. Both modes are valid
(`make config ENV=local|prod` render without errors), prod keeps BOTH networks on `metabase`
(`bi` + `orchestrator_default`), local publishes metabase only on `127.0.0.1`,
`profiles` are cleaned out, the names (project `bi`; services `bi-postgres`/`metabase`/`nginx-tls`;
networks `bi`/`orchestrator_default`; volumes `bi-pgdata`/`bi-letsencrypt`) are **identical to the old
structure** → migration = recreate-in-place, `down -v` is nowhere in the `up` chain.
NO bugs of the level "breaks prod / loses data on an ordinary event" were found.
Findings — one migration gate on `.env` and documentation drift.

---

## What was checked and how

| Question | How | Result |
|---|---|---|
| local/prod merge is valid | `make config ENV=local`, `ENV=prod` | OK, both render |
| prod metabase carries both networks | config ENV=prod → `networks: bi, orchestrator_default` | OK, `bi` is not lost |
| local is loopback only | config → `host_ip: 127.0.0.1`, `published: 3000` | OK |
| `profiles` cleaned out | grep over the new compose files + config output | OK, none |
| Names = prod (recreate-in-place) | compared with `git show HEAD:docker-compose*.yml` | OK, they match |
| `ENV` reaches the sub-make | `make -n up ENV=prod` | OK, the sub-make takes prod files (`export ENV` + CLI override) |
| local `up` stops at metabase | `make -n up` | OK, nginx is not started |
| prod order | `make -n up ENV=prod` | OK: bi-postgres → metabase → nginx-tls |
| `build` from the needed files | `make -n build` | OK, base+prod, `build nginx-tls` |
| `down`/`destroy` | `make -n down`, `make -n destroy` | `down`=base+local+prod (volume survives); `destroy`=`base down -v` (removes the volume) |
| only `MB_DB_PASS` is required | grep `:\?` over the new compose files | OK, the only `:?`; the rest are `:-` defaults |
| prod defaults are not masked | `docker compose --env-file <clean> … config` | MB_SITE_URL → `https://bi.apple-certificate.solutions:8443/`, port 8443 |
| secrets not in git | `git ls-files`, `.gitignore` | OK (see below) |

---

## Findings by severity

### [Silent degradation / migration gate] A legacy `.env` on prod can override the defaults
The redesign moved non-secrets (`MB_SITE_URL`, image tags, ports, DB names) into compose
defaults (`${VAR:-…}`) and cut `.env.example` down to 4 secrets. But `.env` is per-machine and
git-ignored: on the DEV machine it still holds legacy keys (`MB_SITE_URL`, `METABASE_TAG`,
`POSTGRES_TAG`, `NGINX_TAG`, `BI_HTTP_PORT`, `MB_DB_DBNAME`, `MB_DB_USER`). Because of this
`make config ENV=prod` on dev showed `MB_SITE_URL: http://localhost:8088/` (the value
from the dev `.env`), NOT the prod default `:8443`. With a clean env file the `:8443` default is confirmed.
- **Failure scenario (during the prod migration):** if the prod `.env` keeps a legacy `MB_SITE_URL`
  without `:8443` (or otherwise outdated), it silently beats the correct default → Metabase goes
  to `:443` → 403 from the application's nginx. Data is NOT lost, but the UI breaks.
- **Operator action before `make up ENV=prod`:** bring the prod `.env` in line with the new
  `.env.example` (secrets only) OR make sure the remaining `MB_SITE_URL` carries `:8443`.
- Reproducing the default: `docker compose --env-file <(printf 'MB_DB_PASS=x\nSPACESHIP_API_KEY=x\nSPACESHIP_API_SECRET=x\n') -f docker-compose.makefile.yaml -f docker-compose.makefile.prod.yaml config | grep MB_SITE_URL`
- **Needs checking on prod:** the contents of the live `/home/…/bi/.env` (the auditor did not read prod).

### [Silent degradation — hardening] Backup/restore secrets go into the argv of `docker run`
`scripts/db-backup.sh:16` and `scripts/db-restore.sh:20` pass values through
`-e PGPASSWORD="$MB_DB_PASS"`, `-e ENCRYPT_PASSWORD="$BI_BACKUP_ENCRYPT_PASSWORD"` — the value
gets into the argv of the `docker` process → visible in `ps aux` / `/proc/<pid>/cmdline` to any host user
for the duration of the run. Contrast: `scripts/htpasswd-add.sh` is done right (password via stdin into
`openssl passwd -apr1 -stdin`, not in argv).
- **Scenario:** a local unprivileged user on the host grabs the secret during the backup window.
  Severity is low (trusted host, window of seconds), but it is a regression from the htpasswd pattern.
- **Fix:** `set -a; . ./.env` already exports the variables → pass `-e PGPASSWORD` (without `=value`),
  docker picks it up from the environment, argv is clean. Same for `ENCRYPT_PASSWORD`, `PGDATABASE` etc.

### [Documentation drift] `CLAUDE.md`/`docs/connect-datasource.md` call the removed `make prod-up`
Targets `prod-up`/`prod-tls-up`/`tls-up` do NOT exist in the new Makefile (the only entry is `make up ENV=prod`).
But `CLAUDE.md:36,53,71` and `docs/connect-datasource.md:19,22` still say `make prod-up` and
`docker-compose.prod.yml … --profile http`. `CLAUDE.md` was edited in this redesign (157 diff lines) —
so this is an omission, not "not reached yet".
- **Scenario:** during the migration the operator follows `CLAUDE.md`, types `make prod-up` →
  `No rule to make target`. Not data, but friction right at a sensitive moment.
- **Fix:** replace with `make up ENV=prod` in `CLAUDE.md` and `docs/connect-datasource.md`.
  (`plans/plan.md` — historical `[x]` items about the old file names; that is the chronicle, no need to edit.)

### [Info — as intended, no risk]
- **The only data loss path is `make destroy`** (`docker compose … down -v`, volume `bi-pgdata`).
  A separate explicit target, not called from anything, marked `⚠ DESTRUCTIVE`. `down` (base+local+prod)
  removes the containers of both modes but keeps the volume (`--remove-orphans`, without `-v`). Both are correct.
- **restore** stops/starts metabase through the RENAMED base file
  (`docker-compose.makefile.yaml`, `db-restore.sh:24,32`) — there are no stale references to the old `docker-compose.yml`;
  `stop`/`start` do not recreate the container → the prod network `orchestrator_default` on metabase survives.
- **Scripts:** `preflight.sh` — prod requires `creds.htpasswd`+Spaceship keys, local only `MB_DB_PASS` (OK);
  `render-tls-config.sh` — `spaceship.ini` under `umask 077`, `envsubst '$BI_DOMAIN'` does not touch
  nginx `$` variables (OK); `htpasswd-add.sh` — hidden input, in-place via truncate
  (`cat tmp > file`, inode survives → the bind-mount sees it), other users kept (OK).
- **Port 3000 is not published on prod** (the prod override sets no `ports`; only nginx-tls `:8443` faces outside).
- **Secrets not in git:** `git ls-files` returns only `*.example` (`.env.example`,
  `nginx/creds.htpasswd.example`, `nginx/spaceship.ini.example`); the real `.env`,
  `nginx/creds.htpasswd`, `nginx/spaceship.ini` are covered by `.gitignore`. Values were not read/quoted.
- **Dev `.env` cosmetics:** local `MB_SITE_URL=…:8088` with port `3000` — a mismatch of the
  dev `.env` only, not part of the delivery (`.env.example`), does not affect prod.

---

## Unverified (needs prod access)
1. **Live container/volume names on prod** (`docker ps`, `docker volume ls` on host `api`).
   The "recreate-in-place" conclusion is drawn from the identity of names in the removed `docker-compose*.yml`
   (`git show HEAD:…`), not from the live state. Before the migration confirm that prod
   really has `bi_bi-pgdata`/`bi-pgdata` and project `bi` — otherwise `up` creates a NEW volume (empty metadata).
   Command: `docker inspect bi-postgres --format '{{json .Mounts}}'` + `docker volume ls | grep bi`.
2. **Contents of the prod `.env`** — see the first finding (legacy `MB_SITE_URL`).
3. A real `make up ENV=prod` was not run (the rule — do not roll out); only command assembly
   (`make -n`) and config rendering were checked.
