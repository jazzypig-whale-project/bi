# plans/plan.md — bi (Metabase)

The single task list, top-down by priority. Designs are in `active/`, research in `research/`,
audits in `audits/`. Do not start a second list.

> ⛔ **Cross-cutting condition of all tasks: NEVER TAKE DOWN THE `orchestrator` PROD DB IN ANY WAY.**
> Connection to it — only a read-only user + timeouts, and only in phase 4. See `../CLAUDE.md`.

## Context (from research)

- App DB: PostgreSQL 16.14, container `orchestrator-postgres-1`, database `orchestrator`, **port NOT
  published outside** (loopback `127.0.0.1:5432`) → co-located Metabase joins the `orchestrator_default` network
  without exposure. Analysis: [`research/metabase-api-server-state-2026-07-27.md`](research/metabase-api-server-state-2026-07-27.md).
- Option A (next to it on api) picked: ~2 GB RAM / 1–2 vCPU / ~2 GB disk, fits into the free resources of
  api (6 vCPU, ~14 GB free). Footprint/comparison of A vs B:
  [`research/metabase-deployment-options-2026-07-27.md`](research/metabase-deployment-options-2026-07-27.md).

## Phase 1 — Local stack, WITHOUT the prod DB — ✅ closed

- [x] `docker-compose.makefile.yaml`: `metabase` (stock `v0.60.7`, `/dev/urandom`,
      `mem_limit 2048M`, `MB_JAVA_OPTS -Xmx1g`, healthcheck `/api/health`, `depends_on bi-postgres healthy`)
      + `bi-postgres` (SEPARATE, `16.11`) + `nginx` (`1.28-alpine`, basic-auth). Network `bi`, volume
      `bi-pgdata`, label-schema. Makefile wiring (BUILDKIT/VERSION).
- [x] `nginx/conf.d/metabase.conf` (reverse-proxy → `metabase:3000` + `auth_basic` + `creds.htpasswd`),
      `creds.htpasswd.example`. TLS — per site (phase 2/3, see research/bi-two-nginx-tls).
- [x] `Makefile` (up/down/destroy/config/logs/ps/htpasswd) + `.env.example` + `.gitignore`.
- [x] **Local run PASSED 27.07:** without creds→401, with creds→200, `/api/health`→ok, metadata in
      bi-postgres (160 tables, log "PostgreSQL 16.11 application database ✅"), prod DB not affected.
- [x] `README.md` — quickstart (copy .env.example, make htpasswd, make up).
- [x] Encrypted metadata backup `scripts/db/{db-dump-and-encrypt,db-decrypt-and-restore}.sh` + `make backup/restore` (one-shot postgres container, AES-256). Checked 27.07: backup→584K, decryption with the right key→valid dump (291 tables), with a wrong one→garbage.

## Phase 2 — Rollout to dev — ✅ HTTP stack ready (external TLS postponed to prod)

api-dev landscape (`91.196.35.191`, mirror of prod): app+postgres(`127.0.0.1:5432`)+rabbitmq +
application nginx (`jonasal/nginx-certbot`, host network, **owns 80/443**). 6 vCPU / ~14.5 GB free.
DNS `bi-dev.apple-certificate.solutions → 91.196.35.191` is ready. The application DB is NOT touched in phase 2.

**Deploy mechanism — decided: git clone/pull on the host + compose.** api-dev pulls bi over HTTPS+PAT
(`~/.git-credentials`, credential.helper=store) — checked with `git ls-remote` (SSH to GitHub is not set up).

- [x] On api-dev `git clone` into `/opt/bi` (HTTPS+PAT). Docker — via sudo (ops is not in the docker group).
- [x] `.env` (MB_DB_PASS + BI_BACKUP_ENCRYPT_PASSWORD) + `make htpasswd` (dev creds, hidden input).
- [x] `make up` (http profile, `nginx` on `127.0.0.1:8088`); UI checked through an SSH tunnel (basic-auth) 27.07 —
      401 without creds, login ok, metadata in bi-postgres, prod DB not affected.
- [ ] Data source test — on the DEV DB (if safe), NOT on the prod DB. (In full — phase 4.)

⛔ **External TLS on dev — NOT doing it** (owner's decision 27.07). Reason: **DNS-01 through Spaceship from
Russia is impossible** — a Russian host cannot reach the Spaceship API (behind Cloudflare → 403, measured 27.07); plus
the jonasal image does not know the `spaceship` authenticator. Dev is reachable only through an SSH tunnel to `:8088`.
External TLS moves to prod (phase 3), the way is picked there.

## Phase 3 — Prod, WITHOUT a connection to the prod DB — ✅ closed 27.07.2026

- [x] Stack deployed next to the application on `api.apple-certificate.solutions` (`make prod-tls-up`):
      metabase + own bi-postgres + nginx-tls. Does not disturb the application (mem_limit applied, ~12 GB free on the host).
- [x] Port 3000 is NOT published outside (checked `curl`→refused); the only entry is nginx+basic-auth (root→401).
- [x] **TLS — solution B (DNS-01 Spaceship) WORKED ON PROD.** The earlier "cancelled" record holds only
      for **dev** (api-dev, cf-ray FRA → 403). **Prod (api, cf-ray ARN) does reach the Spaceship API** —
      the real ECDSA cert for `bi.apple-certificate.solutions` was issued via DNS-01 (staging→prod), auto-renewal
      by jonasal. The missing fixes: `CERTBOT_DNS_AUTHENTICATORS=spaceship`, creds in `spaceship.ini`,
      vhost template moved out of `user_conf.d`. Analysis of the dev failure — `research/bi-two-nginx-tls-2026-07-27.md`.
- [x] **External access opened**: `:8443` outside (`BI_HTTPS_PORT=8443`), firewall — rule `iptables_rules_bi`
      in the **vps repo** `group_vars/api_prd.yaml` (DOCKER-USER RETURN by `--ctorigdstport 8443`, prod-only),
      `make iptables`. Checked from outside (2 points): `/api/health`→200, `/`→401, cert valid. `MB_SITE_URL`
      with port `:8443` (otherwise Metabase redirects to `:443` → 403 from the application's nginx).

## Phase 4 — Live connection to the app DB — ✅ closed 27.07.2026

> On PROD the role was created **by hand** (`docker exec ... psql`, the same DDL from `create-metabase-user.sh`), and
> NOT by deploying the orchestrator from `main` — `main` may carry unreleased application changes, it must not be rolled
> to prod. The password is reconciled with `METABASE_DB_PASSWORD` in `/opt/orchestrator/.env` (matched by sha) — so that
> a future main deploy (idempotent `metabase-db-user`) does not overwrite the password and break the connection.

- [x] Read-only role `metabase` in the **PROD** DB: NOT superuser, CONNECT/USAGE/SELECT on `public`,
      `ALTER DEFAULT PRIVILEGES` (future tables), `statement_timeout=30s`, `idle_in_transaction=60s`.
      **+ hardening after the 27.07 audit:** `CONNECTION LIMIT 20` (does not eat up the app DB pool, `max_connections=100`)
      and `lock_timeout=15s`. All codified in `orchestrator/db/create-metabase-user.sh`.
- [x] `docker-compose.makefile.prod.yaml`: metabase ∈ `bi` + `orchestrator_default`; source `postgres:5432/orchestrator`
      connected in the UI under the role `metabase` — **20 tables** synced, reading works.
- [x] Checked through an SSH tunnel before opening iptables; the audit confirmed read-only on live prod (the role
      cannot write/DDL/lock the app DB). Rollback — `DROP ROLE metabase` + detach the network.
- [x] **Audits (clean agents) 27.07:** `AUDIT-bi-firewall-8443-2026-07-27.md` (firewall — no defects),
      `AUDIT-bi-prod-deploy-2026-07-27.md` (prod DB — nothing threatens integrity; F1/F2 applied,
      F3 TEMP-via-PUBLIC and F5 default-ACL accepted as low risk).

## Cards

- [ ] **Capacity what-if timeline** — replaces `pca-capacity-by-hour` (third attempt). Design:
      [`active/2026-11-24-capacity-what-if-timeline-design.md`](active/2026-11-24-capacity-what-if-timeline-design.md).
      Unblocked 2026-11-26: orchestrator `tasks/2026-11-24-fleet-state-history` is live on prod
      (V153 `device_state_tenure` / `account_state_tenure`, history from 2026-11-26 07:45 UTC).
      Design revised against the shipped journals. Plan:
      [`active/2026-11-26-capacity-what-if-timeline-plan.md`](active/2026-11-26-capacity-what-if-timeline-plan.md).
      Acceptance (line 4 ≥ real output for 7 full days) can run from 2026-12-04 at the earliest.

## Repository hygiene

- [ ] **English-only repository** — translate all repo text and add `make check-english`. Design:
      [`active/2026-12-30-english-only-design.md`](active/2026-12-30-english-only-design.md).

## Open questions / decisions (as phases go)

- Metabase version — decided: **`v0.60.7`**. Bump as needed.
- Where to keep htpasswd/passwords for dev/prod (outside git; the site's secret manager).
- Whether a separate dashboard repository/export (serialization) is needed — later.
