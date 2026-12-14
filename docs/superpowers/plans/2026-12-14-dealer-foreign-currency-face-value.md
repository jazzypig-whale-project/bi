# Dealer Foreign-Currency Face Value in ₽ Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show dealer foreign-currency sales in ₽ at the quote's frozen rate: convert them inside the dealer by-client card, add two dealer cards for foreign sales, and mark the legacy cards that cannot see them.

**Architecture:** Native SQL cards as YAML under `cards/`, placed by `dashboards/pear-cider-by-erjan-solutions-automated.yaml`, deployed with `./mbc`. Conversion = `dealer_order.face_amount × quote.fx_rate` (RUB minor units) `/ 100.0`. SQL behaviour is pinned by scenario tests in the throwaway-Postgres harness (`tests/sql/`); repo invariants by `tests/test_dealer_dashboard.py`.

**Tech Stack:** Metabase-as-code YAML (`mbc`), PostgreSQL 16 native SQL, pytest (+ docker for `-m sql`).

**Spec:** `docs/superpowers/specs/2026-12-14-dealer-foreign-currency-face-value-design.md`

## Global Constraints

- Dealer cards: `database: 3`, `collection: pear-cider-automated`, name starts `Dealer · `, SQL starts `-- Database 3 (dealer).`
- New card keys must NOT end in `-dealer` (that suffix means "twin of a legacy card" to the invariant tests).
- Rate = `quote.fx_rate` joined by `q.id = o.quote_id` (inner join; every order has a quote). Never read `fx_rate` table.
- COMPLETED orders only. Values in rubles, `decimals: 0`, suffix `' ₽'`.
- Bucketing: `completed_at` (timestamptz) via `date_bin({{granularity}}::text::interval, (… AT TIME ZONE 'Europe/Moscow'), TIMESTAMP '2000-01-03')` — copy the idiom of the current by-client card; `mbcode/lint_timezone.py` must pass.
- Non-RUB `dealer_pack_line` rows are never converted: own series `Bulk — <Client> (<CUR>, unconverted)`.
- Commit/push only with the owner's explicit permission; `./mbc apply` to the live instance only on the owner's explicit go.

## Review Focus

- A client with RUB and TRY orders in the same bucket must show ONE series with the summed ₽ value (owner chose merge) — Task 1 test `test_foreign_order_merges_into_client_series`.
- The same currency sold at two different rates on two days gives two different ₽ values (rate is per quote, not latest) — Task 1 test `test_rate_is_per_quote`.
- RUB orders: `fx_rate = 1.0`, value must equal the old card's output exactly — Task 1 test `test_rub_order_unchanged`.
- Window card with no foreign sales returns `0`, not an empty result (scalar shows blank otherwise) — Task 2 test `test_window_zero_when_none`.
- Orders tab row 32 reflow and Overview +8 shift must not overlap anything — existing `test_dashcards_do_not_overlap`, run in Task 4.

---

### Task 1: Convert foreign orders in the dealer by-client card

**Files:**
- Modify: `tests/sql/schema.sql` (dealer section, after `dealer_order`)
- Create: `tests/sql/test_dealer_face_value.py`
- Modify: `cards/pca-certificate-face-value-by-day-by-client-dealer.yaml` (SQL, description)
- Modify: `tests/test_dealer_dashboard.py:158-162` (`test_by_client_twin_never_mixes_currencies`)

**Interfaces:**
- Produces (schema, used by Tasks 2–3): `dealer_order` gains nullable `quote_id uuid`, `face_amount bigint`, `face_currency varchar`; new tables `quote(id uuid PK, fx_rate numeric NOT NULL)`, `dealer_pack(id uuid PK, client_id uuid, status varchar, delivered_at timestamptz)`, `dealer_pack_line(id uuid PK, pack_id uuid, face_amount bigint, face_currency varchar, quantity int)`. Columns nullable so `test_order_queue_time.py` inserts still work.
- Produces (test helper in `test_dealer_face_value.py`, reused by Tasks 2–3): `add_sale(db, client_id: str, currency: str, face_minor: int, rate: str, days_ago: float = 0.5, status: str = "COMPLETED") -> None` — inserts a `quote` and a `dealer_order` with `completed_at = now() - days_ago`.

- [ ] **Step 1: Extend `schema.sql`** with the columns/tables above (comment: copied from live Metabase metadata, only what the cards read).

- [ ] **Step 2: Write failing tests** in `tests/sql/test_dealer_face_value.py` (`pytestmark = pytest.mark.sql`; clients `sber`, `railly` like `test_order_queue_time.py`). Read rows with `SELECT day, client, round(face_value, 2) FROM (<card_sql(BY_CLIENT, days=2, granularity='1 day')>) q WHERE face_value <> 0`:
  - `test_rub_order_unchanged`: RUB 150000 @ `1.0` → one row `("Sber", "1500.00")`.
  - `test_foreign_order_merges_into_client_series`: Sber RUB 100000 @ 1.0 + Sber TRY 100000 @ `1.6192324013`, same bucket → exactly one Sber row, `"2619.23"` (1000 + 1000 × 1.6192324013); no label containing `TRY`.
  - `test_rate_is_per_quote`: Sber PLN 3000 @ `19.9869065018` today, PLN 3000 @ `20.0226936852` 1 day ago → two rows `"599.61"` and `"600.68"`.
  - `test_non_completed_ignored`: TRY REJECTED → no rows.
  - `test_foreign_pack_line_stays_unconverted`: DELIVERED pack, line EUR 5000 × 2 → series `"Bulk — Sber (EUR, unconverted)"`, value `"100.00"`.

- [ ] **Step 3: Run** `.venv/bin/pytest tests/sql/test_dealer_face_value.py -m sql -v` — expected FAIL (merge/per-quote tests; current card labels `Sber (TRY)` and does not convert).

- [ ] **Step 4: Change the card SQL.** Orders branch: `JOIN quote q ON q.id = o.quote_id`, amount `o.face_amount * q.fx_rate`, label = client only (drop the currency `CASE`). Pack branch: label suffix `' (' || l.face_currency || ', unconverted)'` when not RUB. Rewrite the header comment and `description` to say: foreign orders converted to ₽ at the quote's frozen rate (`quote.fx_rate`) and summed into the client's series; non-RUB bulk lines (none today) shown unconverted.

- [ ] **Step 5: Replace `test_by_client_twin_never_mixes_currencies`** with `test_by_client_twin_converts_at_quote_rate`: asserts `"JOIN quote q ON q.id = o.quote_id"` and `"o.face_amount * q.fx_rate"` in SQL, `"GROUP BY 1, 2"` still present.

- [ ] **Step 6: Run** `.venv/bin/pytest tests/sql -m sql -v && .venv/bin/pytest tests/test_dealer_dashboard.py -v && ./mbc validate` — expected all PASS, validate clean (queue-time tests still green).

- [ ] **Step 7: Commit** `feat(cards): convert dealer foreign-currency face value to rubles at quote rate`

### Task 2: Foreign-currency sales window card

**Files:**
- Create: `cards/pca-foreign-sales-face-value-window.yaml`
- Modify: `tests/sql/test_dealer_face_value.py`

**Interfaces:**
- Consumes: schema and `add_sale` from Task 1.
- Produces: card key `pca-foreign-sales-face-value-window`, column `face_value_foreign` (bigint rubles), template tag `days` (number, default `'7'`).

- [ ] **Step 1: Failing tests** (`card_sql(WINDOW, days=7, granularity='1 day')`, single row):
  - `test_window_sums_foreign_only`: RUB 100000 @1.0, TRY 100000 @1.6192324013, AED 10000 @22.5844453106 → `[("3878",)]` (TRY 1000 × 1.6192324013 = 1619.23 + AED 100 × 22.5844453106 = 2258.44; RUB excluded).
  - `test_window_respects_days`: TRY sale 10 days ago, `days=7` → `[("0",)]`.
  - `test_window_zero_when_none`: no sales → `[("0",)]`.

- [ ] **Step 2: Run** — FAIL (card file missing).

- [ ] **Step 3: Write the card** (copy shape of `pca-certificates-sent-face-value-window.yaml`): name `Dealer · Foreign-currency sales face value, ₽`, `display: scalar`, database 3, SQL `SELECT COALESCE(round(sum(o.face_amount * q.fx_rate) / 100.0), 0)::bigint AS face_value_foreign … WHERE o.status = 'COMPLETED' AND o.face_currency <> 'RUB' AND o.completed_at >= now() - ({{days}} * INTERVAL '1 day')`. Description: what it sums, rate source, that legacy face-value cards exclude these sales. New random uuid for the `days` tag id. `column_settings` suffix `' ₽'`, decimals 0.

- [ ] **Step 4: Run** `.venv/bin/pytest tests/sql -m sql -v && ./mbc validate` — PASS.

- [ ] **Step 5: Commit** `feat(cards): dealer foreign-currency sales face value window card`

### Task 3: Foreign-currency sales over time by currency

**Files:**
- Create: `cards/pca-foreign-sales-face-value-by-day.yaml`
- Modify: `tests/sql/test_dealer_face_value.py`

**Interfaces:**
- Consumes: schema and `add_sale` from Task 1.
- Produces: card key `pca-foreign-sales-face-value-by-day`, columns `day`, `currency`, `face_value` (rubles), tags `days` (default `'7'`) and `granularity` (text, default `'1 day'`).

- [ ] **Step 1: Failing tests** (`card_sql(BY_DAY, days=3, granularity='1 day')`):
  - `test_by_day_splits_by_currency`: TRY and AED today → two non-zero rows, `currency` `TRY` and `AED`, ₽ values as computed from the rates.
  - `test_by_day_zero_fills`: one TRY sale today, `days=3` → TRY has a row for every spine bucket (4 rows), only the last non-zero.
  - `test_by_day_excludes_rub`: RUB sale only → zero rows.

- [ ] **Step 2: Run** — FAIL.

- [ ] **Step 3: Write the card** — spine/series/LEFT JOIN shape of the by-client card, series = `o.face_currency`, value `COALESCE(sum(o.face_amount * q.fx_rate), 0) / 100.0`. Name `Dealer · Foreign-currency sales over time by currency, ₽`, `display: bar`, `stackable.stack_type: stacked`, dimensions `[day, currency]`, metric `face_value`, y-axis title `Foreign-currency sales face value, ₽`, suffix `' ₽'`, decimals 0.

- [ ] **Step 4: Run** `.venv/bin/pytest tests/sql -m sql -v && ./mbc validate` — PASS.

- [ ] **Step 5: Commit** `feat(cards): dealer foreign-currency sales over time by currency`

### Task 4: Dashboard placement and legacy notes

**Files:**
- Modify: `dashboards/pear-cider-by-erjan-solutions-automated.yaml`
- Modify (description + SQL comment): `cards/pca-certificate-face-value-by-day.yaml`, `pca-certificate-face-value-by-day-by-provider.yaml`, `pca-certificates-sent-face-value-window.yaml`, `pca-certificates-sent-window.yaml`, `pca-average-check-by-day.yaml`, `pca-certificates-sold-by-denomination.yaml`, `pca-certificate-turnover-by-denomination.yaml`
- Modify: `tests/test_dealer_dashboard.py`

**Interfaces:**
- Consumes: card keys from Tasks 2–3. Dashboard parameter ids: Days `821ec3b1`, Granularity `3f9a20c7`.

- [ ] **Step 1: Failing tests** in `tests/test_dealer_dashboard.py`:
  - `FOREIGN_NOTE = "Foreign-currency dealer sales"`; `test_legacy_card_notes_foreign_sales_are_missing` parametrized over the 7 keys: `FOREIGN_NOTE in doc["description"]`.
  - `test_foreign_sales_cards_on_dashboard`: dashcards for both new keys exist; window maps only `821ec3b1`, by-day maps `821ec3b1` and `3f9a20c7`; the window dashcard sits on tab `orders`, row 32, col 16, 8×3; the by-day on `overview`, row 9, col 0, 24×8.

- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_dealer_dashboard.py -v` — FAIL.

- [ ] **Step 3: Legacy cards.** Append to each description: `RUB vouchers only. Foreign-currency dealer sales (bought from giftery) are not in this database — see "Dealer · Foreign-currency sales…".` In the SQL header comment change "the dealer buys every voucher it sells from legacy" to "…every RUB voucher it sells…" (keep the `DEALER pseudo-client 0000…0002` substring the existing invariant needs).

- [ ] **Step 4: Dashboard.** Orders: `dc-certificates-sent-window` size_x 8; `dc-certificates-sent-face-value-window` col 8 size_x 8; add `dc-foreign-sales-face-value-window` col 16, 8×3. Overview: every dashcard with `row >= 9` gets `row += 8` (12 dashcards today); add `dc-foreign-sales-face-value-by-day` row 9 col 0 24×8. Parameter mappings in the shape of the neighbouring dashcards.

- [ ] **Step 5: Run** `.venv/bin/pytest && ./mbc validate` — PASS, including `test_dashcards_do_not_overlap`.

- [ ] **Step 6: Commit** `feat(dashboard): foreign-currency sales cards and legacy gap notes`

### Task 5: Deploy check (owner's go required)

- [ ] **Step 1:** `./mbc diff` — expected: 1 card changed, 2 created, 7 descriptions changed, dashboard changed; nothing else. Show the owner.
- [ ] **Step 2:** Only on the owner's explicit go: `./mbc apply`, then commit `.state/<host>.yaml` (`chore(state): record foreign-currency cards`).
- [ ] **Step 3:** Live check via Metabase MCP (read-only): run the window card for 7 days and compare with a direct query `SELECT round(sum(o.face_amount*q.fx_rate)/100.0) FROM dealer_order o JOIN quote q ON q.id=o.quote_id WHERE o.status='COMPLETED' AND o.face_currency<>'RUB' AND o.completed_at >= now()-interval '7 days'` — equal. Open the dashboard: Sber series has no `(TRY)` label, new cards render.
