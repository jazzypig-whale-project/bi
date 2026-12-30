# Research: two nginx on the api host, 443 for BI, certificate bi.apple-certificate.solutions

Date: 2026-07-27. Status: **research only, nothing was changed**. Prod (`api`) was not touched,
the application was not restarted. Measurements are read-only (ssh `ops@api`, `sudo -n docker …`, `ss`, `nginx -T`,
`dig`). Secrets/private keys were not printed.

Neighbouring infra repo (Ansible-IaC). BI rollout — separately, with the owner's permission.

---

## 1. How the application's nginx is set up (measured)

- Container **`orchestrator-nginx-1`**, image **`jonasal/nginx-certbot:6.2.0-alpine`** —
  the same image as the `nginx_certbot` role in the neighbouring infra repo.
- **Network: `network_mode: host`**. The application compose is in `/opt/orchestrator` (a separate project,
  outside both our repositories; managed by the application team).
- **Listens on `0.0.0.0:80` and `0.0.0.0:443` (+ `[::]`), both as `default_server reuseport`** — that is,
  it **owns 80 and 443 on the host exclusively** (7 worker processes, `ss -tlnp` measurement).
- vhost (`/etc/nginx/conf.d/api.conf`): `server_name api.apple-certificate.solutions`,
  `listen 443 ssl default_server`, `proxy_pass http://127.0.0.1:8080` (container `orchestrator-app-1`,
  published loopback-only `127.0.0.1:8080`).
- **L7 access control**: `/etc/nginx/allow.d/api.apple-certificate.solutions.conf` — a list of `allow`
  (agents/partner `194.54.14.0/24`/the npv01 pool) + `deny all`. That is, at L7 a foreign IP gets 403.
- Port 80 (`redirector.conf`): serves `/.well-known/acme-challenge` from `/var/www/letsencrypt`,
  everything else is `301 → https`.

**Host.** The only public address is **`38.244.138.58/32` on `eth0`** (there is no second external IP;
the rest are docker bridges `172.17/18/19`). 6 vCPU / 16 GB.

## 2. How the application gets its TLS certificate (measured)

- The mechanism is **certbot + Let's Encrypt over HTTP-01** built into the image (webroot `/var/www/letsencrypt`).
  There is one live lineage: **`/etc/letsencrypt/live/api.apple-certificate.solutions/`**, in the
  named volume `letsencrypt` of the `/opt/orchestrator` project (NOT `/opt/nginx`).
- The api firewall (`vps` iptables role, `group_vars/api.yaml`): **`:80` is open to the whole world** (ACME http-01),
  **`:443` is restricted at L3** to the sources `agent_ips + agent_ips_web + partner_ips + resend_ips + dev_ips`.
  That is, 443 is **not** open to the world — this matters for BI (see §4).
- Cloudflare origin / a manually placed cert — **no**. Pure certbot HTTP-01.

## 3. DNS

- **`bi.apple-certificate.solutions` does NOT resolve** (no record) — `dig +short` is empty.
- `api.apple-certificate.solutions` → `38.244.138.58`. Apex `A` is empty.
- The zone `apple-certificate.solutions` is at **Spaceship** (`NS launch1/launch2.spaceship.net`).
- The neighbouring infra repo **already manages the zone through the Spaceship API**: the `nginx_certbot` role
  can do DNS-01 through the `certbot-dns-spaceship` plugin (`nginx_certbot_challenge: dns`), and the key is in the
  vault (`vault_spaceship_api_key/secret`, scope `dnsrecords:read+write` — edits records, cannot take the domain
  away). That is, creating the `A` record `bi → 38.244.138.58` and issuing a DNS-01 cert — **the infrastructure
  is ready**, the key exists.

## 4. Sorting out 443 — comparison of A–D

Hard constraint: **two nginx cannot both listen on 443**, and the app nginx owns 443 exclusively
(host network, `default_server`). Plus the hard rule — **minimum risk for the prod application**.

### (A) The app nginx fronts BI (add a vhost `server_name bi.…` to orchestrator-nginx)
The bi nginx moves to a loopback port without TLS (e.g. `127.0.0.1:8088`), the app nginx proxies to it.
- **Pros**: one TLS terminator, the **standard 443** (no port in the URL), the BI certificate is issued
  automatically by the existing certbot over **HTTP-01** (port 80 is already open to the world) — no separate ACME needed.
- **Cons / risk**:
  - **editing the PROD nginx of the application** in `/opt/orchestrator` (outside our repos) — only with the
    application team; a bad reload hurts the live vhost. Mitigated by: a separate file
    `user_conf.d/bi.*.conf` (additive SNI vhost), `nginx -t` before the reload.
  - **BI is accessed from arbitrary IPs**, while `:443` is closed at L3 by an allow list. To let BI users in,
    **:443 has to be opened to the world at L3** (or to a list of BI IPs, which do not exist). The application stays
    covered by its own L7 `deny all`+allow list, but **defense-in-depth at L3 is removed** — this is a change of
    the prod security posture. The owner's decision.

### (B) Own bi nginx on a second host port (e.g. `8443`) with its OWN cert
- **Pros**: **zero edits of `/opt/orchestrator`** — full isolation from the prod nginx, **risk for the application
  ~zero**. The BI stack is self-contained (own `jonasal/nginx-certbot`).
- **Cons**:
  - **port 80 is taken by the application → HTTP-01 for BI is impossible**. So the cert is only via **DNS-01
    (Spaceship)** — but the tooling and the key are already in the infra repo (see §3), this is solvable.
  - **non-standard port `:8443`** in the URL (`https://bi.…:8443`) — ugly, some corporate
    networks cut it. Open `8443` in the api firewall (L3 to the world, since the IPs are arbitrary; the filter is basic-auth).

### (C) bi nginx on 443 on a DEDICATED IP
- **Not available now**: the host has one public address (`38.244.138.58/32`). A second IP has to be ordered from
  the provider. Rejected (until the IP is ordered).

### (D) External shared reverse proxy / Cloudflare terminates TLS, both upstreams over http
- The zone is at Spaceship, api is **not** proxied through CF; doing so would mean moving the prod ingress to
  CF (proxying api). **Touches the live path of the application** and adds an external dependency.
  For the BI task — excessive and risky. Rejected.

### Recommendation
The priority of the hard rule is **minimum risk for the prod application**, so by default:

> **(B) — own bi nginx, separate port, DNS-01 Spaceship. Zero changes in `/opt/orchestrator`.**
> This is the only option where the application's prod nginx is not touched at all.

If the owner decides that the **standard 443 for BI is mandatory** (no `:8443` in the URL) — then **(A)**, but
knowingly: a prod nginx edit with the application team + opening `:443` to the world at L3 (the application stays behind
its own L7 `deny all`). With (A) the BI certificate needs no separate ACME — the existing
certbot issues it over HTTP-01.

Trade-off nuance: (B) gives isolation at the price of a non-standard port; (A) gives the standard 443 at the price of two
prod edits. "Touches prod the least" = **B**.

## 5. Concrete path for the `bi.apple-certificate.solutions` certificate

**Precondition for ANY option:** create the DNS record **`A bi.apple-certificate.solutions →
38.244.138.58`** in the Spaceship zone (zone owner / with the same API key that is already in the vault).

- **Option B (recommended) — DNS-01, own certbot in the bi stack:**
  port 80 is taken by the application, so HTTP-01 is unavailable → **DNS-01 only**. A ready sample is
  the `nginx_certbot` role (neighbouring infra repo) in `challenge: dns` mode: a derived image of
  `jonasal/nginx-certbot` + the `certbot-dns-spaceship==1.0.4` plugin (Debian base, not alpine —
  musl breaks the pip build), `dns-credentials.ini` (0600, from vault `vault_spaceship_api_key/secret`),
  `CERTBOT_DNS_PROPAGATION_SECONDS: 60`. Move this mechanism into `bi/docker-compose` (or a separate
  override), replacing the current BI `nginx` (now `nginx:1.28-alpine`, `8080:80`, HTTP+basic-auth only)
  with `nginx-certbot` with a TLS vhost on `8443` and the same basic-auth. **Be sure to do
  `STAGING=1`/`--dry-run` first**, then the prod cert.

- **Option A — reuse the application's certbot (HTTP-01), a separate certbot is NOT needed:**
  add `user_conf.d/bi.apple-certificate.solutions.conf` to orchestrator-nginx with
  `server_name bi.…` + basic-auth + `proxy_pass` to the bi nginx (loopback, without TLS). The image itself issues a
  second lineage over HTTP-01 (80 is already open to the world). The BI nginx then has no certbot, just basic-auth on
  an internal port.

- **Cloudflare origin** — not applicable (the zone is at Spaceship, api is not behind CF). Not recommended.

## Open questions for the owner
1. Is the standard `:443` for BI mandatory (→ A, prod nginx edit + open 443 to the world at L3) or is a
   separate port `:8443` acceptable (→ B, isolation, DNS-01)?
2. Who edits the Spaceship zone and may the API key from the `vps` vault be reused to write the `bi A` record?
3. With (A) — agreement with the application team on editing the `/opt/orchestrator` nginx.
