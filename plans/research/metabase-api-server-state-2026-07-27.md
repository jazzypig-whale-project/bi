# Metabase on api: server state and DB access (research, read-only)

Date: 2026-07-27. Host: `api.apple-certificate.solutions` (prod, cluster 1).
Method: reads only, through `ssh ops@api…` + `sudo -n docker …` / `psql` inside the container.
NO changes were made. Secrets (DB passwords, `SPRING_DATASOURCE_URL` with its query string)
were NOT printed — the report has only the fact of presence and safe fields (host/port/db/user).

## TL;DR (the main question — port publishing)

The DB is **NOT published outside**. Postgres is published only on `127.0.0.1:5432` (host loopback),
there is no external access. So: **co-located Metabase is the best way**: it joins the docker network
`orchestrator_default` and talks to `postgres:5432` without any exposure and without changing the
firewall. A separate machine would require publishing the port/a tunnel — extra risk, not needed.
Resources for co-location are plentiful. There is no existing Metabase/BI on the host.

## 1. What the DB is (measured)

- Type/version: **PostgreSQL 16.14** (image `postgres:16`), Debian build.
- Container: **`orchestrator-postgres-1`**, status `Up (healthy)` ~39 h.
- Application DB: **`orchestrator`**, size **~26 MB**, 20 tables (besides `postgres`/templates).
- The DB is local (not external/not managed) — lives as a container on this same host.
- Application stack (image / ports):
  - `orchestrator-app-1` (`orchestrator-app`) — `127.0.0.1:8080->8080` (Spring application)
  - `orchestrator-postgres-1` (`postgres:16`) — `127.0.0.1:5432->5432`
  - `orchestrator-rabbitmq-1` (`rabbitmq:3.13-management`) — `0.0.0.0:5671-5672`, `127.0.0.1:15672`
  - `orchestrator-nginx-1` (`jonasal/nginx-certbot`) — network `host`
  - The stack is deployed from ANOTHER repo (compose `orchestrator`), not from this Ansible repo.

## 2. DB port publishing (measured — the key point)

- `docker port orchestrator-postgres-1` → `5432/tcp -> 127.0.0.1:5432` (loopback only).
- `ss -tlnp`: 5432 is listened only on `127.0.0.1` (docker-proxy). Outside (0.0.0.0) — NOT listening.
- Only rabbitmq `5671/5672` are published outside on `0.0.0.0`, but the firewall cuts them (see §6).
- Conclusion: the DB cannot be reached from outside the host. Inside the docker network — by the name `postgres:5432`.

## 3. Docker networks (measured)

- Network of the application+DB: **`orchestrator_default`** (bridge, subnet 172.19.0.0/16).
  - `orchestrator-postgres-1` — ip 172.19.0.2, aliases `orchestrator-postgres-1`, **`postgres`**
  - `orchestrator-app-1` — ip 172.19.0.4, aliases `orchestrator-app-1`, `app`
  - `orchestrator-rabbitmq-1` — ip 172.19.0.3, aliases `orchestrator-rabbitmq-1`, `rabbitmq`
- There is also the network `nginx_default` (while nginx is actually in `host`).
- **For Metabase**: connect it to the network `orchestrator_default`, then DB host = `postgres`,
  port `5432`, database `orchestrator`. No exposure needed.

## 4. How the application connects to the DB (measured, without secrets)

- `SPRING_DATASOURCE_URL=jdbc:postgresql://postgres:5432/orchestrator` (query string dropped).
- `SPRING_DATASOURCE_USERNAME=orchestrator`.
- Password: present in env (the fact holds), the value was NOT printed.
- That is, the application talks to the DB by the docker DNS name `postgres` in the network `orchestrator_default`.

## 5. Resources for co-location (measured)

- CPU: **6 vCPU** (`nproc=6`), load average ~0.33 (idle).
- RAM: 16 GB total, **~14.3 GB available** (used ~1.7 GB, the rest is buff/cache), swap = 0.
- Current consumption of the stack (`docker stats`): app ~600 MiB, rabbitmq ~178 MiB, postgres ~135 MiB,
  nginx ~14 MiB — **~0.9 GB** in total.
- Disk: `/` 79 GB, 30 GB used (40%), **~46 GB free**.
- Conclusion: there is a large margin of resources for Metabase (~1–2 GB JVM + its own metadata DB).
  - Note (not a blocker): rabbitmq showed CPU 113% at the moment of measurement — a one-off spike/its own load,
    unrelated to Metabase; recorded as an observation.

## 6. Security (measurement + hypothesis)

Confirmed by measurement:
- Postgres is unreachable from outside (loopback-only, §2).
- Firewall (`inventories/nl/group_vars/api.yaml`, chain `DOCKER-USER`): rule `899` drops
  all external inbound to published container ports (5432/5672/8080/15672 etc.), the exception is
  5671 (AMQPS) from `agent_ips` only. That is, even if someone published 5432 on 0.0.0.0, it would be cut off.
- DB roles (`pg_roles`): the only login role is **`orchestrator` (SUPERUSER)**. The rest are the
  standard built-in `pg_*` (without login). There is **NO separate read-only user.**

Hypothesis / what to consider during implementation (check on site, do not change now):
- For Metabase it is desirable to **create a separate read-only user** in the `orchestrator` DB
  (`CONNECT` + `USAGE` + `SELECT` on the needed schema; `default privileges`), not to give it the superuser
  `orchestrator`. That is a change in ANOTHER repo/on the DB — outside this research.
- Metabase needs **its own metadata DB**: either the built-in H2 (volume), or a separate database `metabase`
  in this same postgres (then `metabase` is a separate user/database). Recommendation — a separate
  database in postgres, not H2, for prod reliability.
- The Metabase web UI (port 3000) need not/must not be published outside without a filter: the firewall
  drops it anyway, but the right way is to proxy it through nginx (like the API) or bind it to loopback +
  Dozzle-like access. Publishing 3000 outside = a risk, avoid it.

## 7. Is there a Metabase/BI already? (measured)

No: `docker ps -a | grep -i metabase` is empty, `docker volume ls | grep metabase` is empty.

## What remains "live / outside this research"

- The exact schema/tables of the `orchestrator` DB (which data to show) — look when the dashboards are specified.
- Creating the read-only role and the metadata DB — an operation in the `orchestrator` stack (another repo), with the owner.
- The form of the Metabase deploy (in the `orchestrator` compose next to it, or a separate compose with the `external`
  network `orchestrator_default`) — an operations decision.
