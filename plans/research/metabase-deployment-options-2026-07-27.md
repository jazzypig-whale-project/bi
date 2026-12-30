# Research: Metabase footprint and deployment options (cluster 2)

> Snapshot as of **2026-07-27**, read-only. Rollout — separately, only with the owner's permission.
> The app DB type and the publishing of its port are determined by **cluster 1** (live survey of api) — not duplicated here.

## Summary (~200 words)

Metabase is a JVM application (current branch **Metabase 63 / OSS v0.63.x**, July 2026). The base
footprint per the docs: **1 CPU + 1 GB RAM**, plus **+1 CPU / +2 GB RAM for every 20 concurrent
users**. **Local measurement** (`metabase/metabase:latest`, image **1.03 GB**): idle RSS
**~1.46 GiB** without a heap cap, **~1.16 GiB** with `-Xmx1g`; idle CPU ~0. Under dashboards memory grows towards
`-Xmx` — on prod it has to be capped explicitly.

**Metadata:** the built-in **H2 MUST NOT be used in prod** (docs: over time it "gets irrecoverably corrupted",
locks, loss of configs). An **external app DB — PostgreSQL** is required (a separate DB/schema, not the
warehouse). Metabase metadata itself is small (usually tens to hundreds of MB — questions/dashboards/users, WITHOUT
the application's data).

**A (next to it on api):** Metabase in the application's docker network, app DB by service name, the port is NOT
published outside. Cheap, safe network-wise; the downside is competition for RAM/CPU with prod (mitigated by
`-Xmx` + Docker `mem_limit`/`cpus`). Budget: **~2 GB RAM (heap 1–1.5 GB), 1–2 vCPU, ~1.5 GB disk**
out of 14 free — fits.

**B (separate VM):** isolation, but the app DB has to be reached across hosts (port publishing/tunnel — risk and
work), + the cost of the VM (min. **2 vCPU / 4 GB / 20+ GB disk**).

**Recommendation: option A** + external Postgres + read-only user for the app DB + UI behind nginx/VPN.

---

## 1. Metabase footprint (current version, 2026)

**Version.** The current release branch is **Metabase 63** (July 2026), OSS numbering `v0.63.x`
(the latest point release at the time of the snapshot is `v0.62.1.3` of 10.06.2026 in branch 62; 63 is the newest major).
LTS is supported for 14 months, non-LTS usually ~2 months. The product is one fat JVM jar (uberjar) in a
Docker image on a JRE (Eclipse Temurin).

**Official requirements (Metabase docs, "Metabase in production"):**
- Base: **1 core + 1 GB RAM**.
- Scaling Metabase: **+1 CPU and +2 GB RAM for every 20 concurrent** users.
  Example from the docs: 40 concurrent → 3 cores + 5 GB.
- Separately the Postgres app DB: base **1 CPU + 2 GB**, then **+1 CPU / +1 GB for every 40 concurrent**.
- JVM heap: `JAVA_TOOL_OPTIONS: -Xmx<80% RAM>m` (leave ~20% for non-heap).
- Monitoring threshold: CPU 80–90 %, RAM 80 %, app DB disk 80 %.
- The default connection pool to the app DB is 15 (`MB_APPLICATION_DB_MAX_CONNECTION_POOL_SIZE`).

**JVM heap.** By default the JVM takes max heap = 25 % of host RAM → on api (16 GB) that is **up to ~4 GB**,
even if Metabase does not actually need that much. On prod it has to be limited explicitly:
`JAVA_OPTS="-Xmx1g"` (or `-Xmx2g`) / `JAVA_TOOL_OPTIONS`. The full container RSS = heap + non-heap
(metaspace, threads, off-heap) → always noticeably larger than `-Xmx` itself.

**Local measurement (confirmed, docker on a local host, NOT api; containers removed, image
removed):**

| Scenario | Container idle RSS | Idle CPU | Note |
|---|---|---|---|
| default heap (no `-Xmx`, H2) | **~1.46 GiB** | ~0 (transient 6–8 %) | heap cap = 25 % of host RAM |
| `-Xmx1g` (H2) | **~1.16 GiB** | ~0 | non-heap ~0.16 GiB on top of heap |
| image `metabase/metabase:latest` | — | — | **1.03 GB** on disk |
| initialization time | — | — | ~50 s until "Initialization COMPLETE" |

Conclusion from the measurement: **the idle floor is ~1.1–1.5 GiB RSS** even with the cap; plan not by `-Xmx` but by
the full RSS. Under load (several dashboards/heavy queries/result cache) memory grows towards
`-Xmx`, CPU — in bursts while a query renders.

**Disk.**
- Image: **~1.03 GB**.
- App DB (Metabase metadata): questions, dashboards, collections, users, permissions, revision history,
  task log, optionally result cache and audit. **The application's data is NOT stored here** — only
  metadata. Typically **tens to hundreds of MB**, slow growth; the result cache can be limited/disabled.
- Total for option A: **~1.5–2 GB** of disk (image + the Postgres app DB volume).

## 2. Metadata: H2 vs external (Postgres)

- **H2 (built-in, default)** — only for demo/local. The docs say directly: **do not use** it in prod,
  it "eventually gets irrecoverably corrupted" → loss of all questions/dashboards; file locks, poorly
  survives restarts/backups. **For prod analytics — no.**
- **External PostgreSQL** — officially recommended (MySQL/MariaDB are acceptable, but Postgres is
  "strongly" preferred). Gives reliability, proper backups, safe restart/upgrade.

**Metadata recommendation:** a **separate Postgres app DB** (`metabase`) with its own user —
either a new small database on the existing api Postgres (if it is Postgres — cluster 1 clarifies),
or a separate lightweight Postgres container. This is **Metabase's app DB**, it must not be confused with the
warehouse/application DB that Metabase connects to in order to READ data. The resource impact is small:
+~0.2–0.5 GB RAM for the Postgres process, disk — tens of MB. Configured with env variables
`MB_DB_TYPE=postgres`, `MB_DB_HOST/PORT/DBNAME/USER/PASS` (H2→Postgres migration is supported, but
it is better to start on Postgres right away — a clean start without the "limited support" migration).

## 3. Option A — next to the application on api

The Metabase container is in the same docker network as the application. The app DB (metadata) is reached by service
name inside the network; **port 3000 is not published outside** — only through an nginx vhost. Metabase talks to the
application DB by the internal address under a **read-only** user.

- **Pros:** simple; the application DB is reachable internally (no publishing outside needed → cluster 1 can
  confirm that the DB port need not be opened at all); no cross-host exposure; one host for backup/logs
  (Dozzle is already there).
- **Cons / risks:** competition for RAM/CPU with prod (orchestrator + nginx + application DB);
  shared fate with the host (api goes down — analytics goes down too); a heavy ad-hoc query from Metabase can
  load the application DB (mitigation: read-only user + `statement_timeout`, a separate replica if one
  appears).
- **Mandatory mitigations:** `JAVA_OPTS=-Xmx1g` (or 2g), Docker `mem_limit: 2g` + `cpus: "1.5"`,
  `restart: unless-stopped`, healthcheck, nginx + basic-auth/OIDC or access only through VPN.

**Resource estimate for A (for a small team, a few concurrent users):**

| Resource | Budget | Out of what is available on api |
|---|---|---|
| RAM | ~2 GB (heap 1–1.5 GB + non-heap) | out of ~14 GB free — ok |
| CPU | 1–2 vCPU (bursts per query) | out of 6 vCPU — ok |
| Disk | ~1.5–2 GB (image + app DB) | ok |
| app DB Postgres | +0.2–0.5 GB RAM, tens of MB | ok |

## 4. Option B — separate machine

Metabase (+ its app DB) on a dedicated VM, isolated from prod.

- **Pros:** full isolation of resources and fate; upgrade/restart of Metabase does not touch prod.
- **Cons:** the **application DB has to be reached across hosts** — either publish the DB port outside
  (widens the attack surface, undesirable), or build a tunnel (WG/SSH — work + one more
  failure path); a read-only user for the app DB is all the more mandatory; **+the cost of the VM** and its upkeep
  (OS updates, backups, monitoring — one more host in the fleet).

**Resource estimate for B (minimal VM for Metabase + app DB Postgres):**

| Resource | Minimum | Comfortable |
|---|---|---|
| RAM | 4 GB (Metabase ~2 + Postgres ~1 + OS ~1) | 8 GB |
| CPU | 2 vCPU | 2–4 vCPU |
| Disk | 20 GB | 40 GB |
| Cost | +1 VDS (roughly the cheapest 2/4/40 plan) | — |

## 5. Security (both options)

- **Read-only to the application DB.** Metabase connects to the warehouse under a **dedicated read-only**
  user (`CONNECT` + `SELECT` on the needed schemas/tables), **not** under the application's app user. The Metabase
  docs recommend exactly this; write roles (uploads/actions/transforms/persistence) — only if the
  features are deliberately needed, do NOT grant by default. Plus `statement_timeout` on this user, so that
  a heavy ad-hoc query does not take down the DB.
- **The UI is not naked on the internet.** Only behind an nginx vhost with auth (basic/OIDC) or access through VPN;
  do not publish container port 3000 outside. HTTPS is mandatory.
- **Secrets** (`MB_DB_PASS`, the read-only user's password) — through the environment/secret mechanism, not in argv
  (the rule in this repo is the same — no secret on the command line).

## 6. Reusing an existing Metabase (context)

The session has the MCP `metabase-litellm` — this is a **separate Metabase instance connected to the
litellm DB**, not to the application DB. As a ready instance for application analytics it is **not suitable**
(different data source, different role). Noted as context; if cluster 1 finds some other
Metabase on api — it has to be considered separately, but the currently known one is for litellm.

## Recommendation

**Option A** (Metabase next to the application on api, in the application's docker network) with an **external Postgres
app DB**, a read-only user for the application DB, UI behind nginx+auth/VPN and hard limits
(`-Xmx` + Docker mem/cpu limits). The budget of ~2 GB RAM / 1–2 vCPU / ~2 GB disk fits into the ~14 GB
free on api and requires no cross-host exposure of the DB. Keep option B in reserve in case Metabase
load starts to disturb prod or hard isolation is required — then move it to a separate
VM with a DB replica.

---

### Sources
- Metabase — Running Metabase in production (Learn):
  https://www.metabase.com/learn/metabase-basics/administration/administration-and-operation/metabase-in-production
- Troubleshooting memory / JVM (docs): https://www.metabase.com/docs/latest/troubleshooting-guide/running
- Configuring the application database (docs):
  https://www.metabase.com/docs/latest/installation-and-operation/configuring-application-database
- Migrating from H2 (docs): https://www.metabase.com/docs/latest/installation-and-operation/migrating-from-h2
- Database users, roles, privileges (docs): https://www.metabase.com/docs/latest/databases/users-roles-privileges
- Version support / releases: https://www.metabase.com/version-support/ · https://www.metabase.com/releases/
- Local measurement: `metabase/metabase:latest` (image 1.03 GB), idle RSS ~1.46 GiB (default heap) /
  ~1.16 GiB (`-Xmx1g`), docker on a local host 2026-07-27; containers and image removed after the measurement.
