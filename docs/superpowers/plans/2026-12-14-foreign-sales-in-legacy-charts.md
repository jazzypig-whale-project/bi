# Foreign Sales in Legacy Charts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show foreign-currency dealer sales on three legacy charts as an extra stacked series, move the by-currency chart to Orders, and drop "Dealer · " from all card names.

**Architecture:** Three new dealer-DB (database 3) native cards return foreign sales in the shape of the legacy card they join; each is attached to its legacy dashcard through the dashcard `series:` list (precedent: `dc-flow-by-hour`). Renames are YAML edits in `cards/` and `dashboards/`, pushed with `./mbc apply`.

**Tech Stack:** Metabase-as-code YAML, PostgreSQL native SQL, pytest (`tests/test_dealer_dashboard.py` repo invariants, `tests/sql/` throwaway-Postgres harness via docker).

**Spec:** `docs/superpowers/specs/2026-12-14-foreign-sales-in-legacy-charts-design.md`

## Global Constraints

- Foreign = `dealer_order.status = 'COMPLETED' AND face_currency <> 'RUB' AND face_amount IS NOT NULL`, joined `quote q ON q.id = o.quote_id`; ₽ = `face_amount * q.fx_rate / 100.0`.
- Bucketing identical to `cards/pca-foreign-sales-face-value-by-day.yaml`: `date_bin({{granularity}}::text::interval, completed_at AT TIME ZONE 'Europe/Moscow', TIMESTAMP '2000-01-03')`, zero-filled spine over `{{days}}`, tags `days` (default '7') and `granularity` (default '1 day').
- New SQL starts with `-- Database 3 (dealer).`; collection `pear-cider-automated`; `type: question`, `display: bar`.
- Series labels: card 1 `Foreign currencies`, card 2 `Others`, card 4 `Foreign currencies` (never `Other`).
- Filters on attached series: Days `821ec3b1` and Granularity `3f9a20c7` only (never Provider `5c1d7a3e`).
- Card keys unchanged (keep `-dealer` suffix). "Legacy ·" names unchanged.
- Read-only toward the app DB; no DDL. Commit and push only with the owner's explicit permission (bi/CLAUDE.md). `.state/<host>.yaml` must be committed after `apply`.
- Run Python via `.venv/bin/pytest`; SQL tests need the `docker` CLI.

## Review Focus

1. Multi-card `series_settings` keys for a card with **no breakout** (Overview: `face_value`, `face_value_today` + foreign `face_value`). Two cards both emitting a column named `face_value` may collide; expected: three distinct, correctly colored legend entries. Task 3 verifies the key format against Metabase source before writing keys and checks it live in Task 4.
2. Window with no foreign sales at all: new cards must still return a zero series (constant label), not zero rows, or the legend entry vanishes and stacked totals look broken. Pinned in Task 2 (`test_*_zero_filled_without_sales`).
3. Provider filter set to Beeline on the by-provider chart: "Others" is not filtered (Provider is not mapped to it). Accepted; stated in the card description (Task 2).
4. `Granularity = 1 hour`: foreign and legacy buckets must align on the same `date_bin` origin, or the stacked bars split. Pinned by identical spine SQL; Task 2 tests a 1-hour bucket.
5. Renamed card name now equals an archived legacy twin's name: dashboard must show only non-archived cards (existing `test_dashboard_shows_no_archived_card` keeps guarding).

---

### Task 1: Drop "Dealer · " from names

**Files:**
- Modify: every `cards/*.yaml` whose `name:` starts with `Dealer · ` (16 files, incl. archived `pca-dealer-clients-switched`)
- Modify: `cards/pca-flow-by-hour-dealer.yaml` (SQL label `'Dealer · Ordered'` → `'Ordered'`, `series_settings` key, description)
- Modify: `cards/pca-flow-by-hour.yaml` (SQL comment line 18 and `series_settings` key `Dealer · Ordered` → `Ordered`)
- Modify: `dashboards/pear-cider-by-erjan-solutions-automated.yaml` (`card.title` at lines 344, 377, 607, 629; flow `series_settings` key/title at 260-261 → `"Flow over time — ordered: Ordered"`, title `Ordered`)
- Modify: descriptions/comments that quote a renamed card ("Dealer · Foreign-currency sales…" → "Foreign-currency sales…") in non-archived cards. Archived legacy cards: leave.
- Test: `tests/test_dealer_dashboard.py`

**Interfaces:**
- Produces: new card names, used as `series_settings` key prefixes in Task 3: `Foreign-currency sales over time by currency, ₽`, `Foreign-currency sales face value, ₽`, `Certificate face value over time by client, ₽` (dealer), `Flow over time — ordered`.

- [ ] **Step 1: Update tests to the new rule**

In `tests/test_dealer_dashboard.py`:
- `test_dealer_twin_follows_conventions` and `test_dealer_clients_switched_follows_twin_conventions`: replace `startswith("Dealer · ")` with `assert not twin["name"].startswith("Dealer")`.
- `test_stacked_dashcard_series_colours_use_multi_card_keys`: replace the prefix check with a database check — a label must belong to the `series_settings` of the card whose name is the key prefix:
  ```python
  by_name = {card["name"]: card for card in cards}
  assert label in by_name[name]["visualization_settings"].get("series_settings", {}), key
  ```
- Add:
  ```python
  def test_no_live_card_or_title_carries_dealer_prefix():
      for path in (REPO / "cards").glob("*.yaml"):
          doc = yaml.safe_load(path.read_text())
          assert not doc["name"].startswith("Dealer · "), path.name
      text = DASHBOARD.read_text()
      assert "Dealer · " not in text
  ```

- [ ] **Step 2: Run, expect FAIL**

Run: `.venv/bin/pytest tests/test_dealer_dashboard.py -q`
Expected: FAIL on `test_no_live_card_or_title_carries_dealer_prefix` and the convention tests.

- [ ] **Step 3: Do the renames listed under Files**

- [ ] **Step 4: Run, expect PASS**

Run: `.venv/bin/pytest tests/test_dealer_dashboard.py -q && make mbc-validate`
Expected: all pass, validate clean.

- [ ] **Step 5: Commit** (with owner permission)

```bash
git add cards dashboards tests/test_dealer_dashboard.py
git commit -m "refactor(cards): drop Dealer prefix from card names"
```

### Task 2: Three foreign-series cards

**Files:**
- Create: `cards/pca-foreign-sales-face-value-by-day-total.yaml` — name `Foreign-currency sales over time, ₽`; columns `day`, `face_value` (numeric ₽); `series_settings: {face_value: {title: Foreign currencies}}`.
- Create: `cards/pca-foreign-sales-face-value-by-day-others.yaml` — name `Foreign-currency sales over time as Others, ₽`; columns `day`, `provider` (constant `'Others'`), `face_value`; `graph.dimensions: [day, provider]`.
- Create: `cards/pca-foreign-certificates-sent-by-day.yaml` — name `Foreign-currency certificates sent over time`; columns `hour`, `denomination` (constant `'Foreign currencies'`), `certificates` (count of orders, bigint); `graph.dimensions: [hour, denomination]`.
- Test: `tests/sql/test_foreign_series.py`

Each description: "Foreign-currency dealer sales (COMPLETED, non-RUB), converted at the quote's frozen rate; attached as a series to <legacy card name>. Not filtered by Provider." (omit the last sentence for the count card; the count card says "one completed foreign order = one certificate").

**Interfaces:**
- Consumes: Global Constraints SQL pieces.
- Produces: card keys above, columns as listed, label values `Foreign currencies` / `Others` / `Foreign currencies`.

- [ ] **Step 1: Write failing SQL tests** in `tests/sql/test_foreign_series.py` (pattern and `add_sale` helper as in `tests/sql/test_dealer_face_value.py`; `pytestmark = pytest.mark.sql`)

```python
def test_total_converts_and_excludes_rub(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    add_sale(db, SBER, "USD", 20000, "81.83")
    assert [r[-1] for r in nonzero(TOTAL, db)] == ["17985.23"]   # 1619.23 TRY-in-₽ + 16366.00 USD-in-₽

def test_total_zero_filled_without_sales(db):
    rows = run(TOTAL, db, days=2)
    assert rows and all(r[-1] == 0 for r in rows)

def test_others_label_is_constant(db):
    add_sale(db, SBER, "AED", 5000, "22.1")
    assert {r[1] for r in run(OTHERS, db, days=2)} == {"Others"}

def test_others_zero_filled_without_sales(db):
    rows = run(OTHERS, db, days=2)
    assert rows and {r[1] for r in rows} == {"Others"} and all(r[2] == 0 for r in rows)

def test_count_counts_completed_foreign_orders(db):
    add_sale(db, SBER, "TRY", 100000, "1.6")
    add_sale(db, SBER, "TRY", 100000, "1.6")
    add_sale(db, SBER, "EUR", 100000, "95", status="FAILED")
    add_sale(db, SBER, "RUB", 100000, "1.0")
    assert sum(r[2] for r in run(COUNT, db, days=2)) == 2
    assert {r[1] for r in run(COUNT, db, days=2)} == {"Foreign currencies"}

def test_hourly_buckets_align_with_legacy_origin(db):
    add_sale(db, SBER, "TRY", 100000, "1.6", days_ago=0.1)
    rows = run(TOTAL, db, days=1, granularity="1 hour")
    assert all(r[0].minute == 0 and r[0].second == 0 for r in rows)
```

`run(key, db, days, granularity='1 day')` wraps `card_sql(key, days=..., granularity=...)` in `db.rows`; `nonzero` filters `face_value <> 0` and rounds to 2 decimals. Match the row types the harness returns (see `test_dealer_face_value.py`, which compares strings — follow that).

- [ ] **Step 2: Run, expect FAIL**

Run: `.venv/bin/pytest tests/sql/test_foreign_series.py -q`
Expected: FAIL, card files missing.

- [ ] **Step 3: Create the three cards** — copy the spine/filter SQL from `pca-foreign-sales-face-value-by-day.yaml`, drop the currency breakout, emit the constant label. New template-tag ids: fresh UUIDs. `column_settings` suffix ` ₽`, 0 decimals on ₽ cards.

- [ ] **Step 4: Run, expect PASS**

Run: `.venv/bin/pytest tests/sql/test_foreign_series.py -q && make mbc-validate`
Expected: PASS, validate clean.

- [ ] **Step 5: Commit** (with owner permission)

```bash
git add cards/pca-foreign-* tests/sql/test_foreign_series.py
git commit -m "feat(cards): foreign-currency series cards for legacy charts"
```

### Task 3: Attach series, move the by-currency chart, update legacy notes

**Files:**
- Modify: `dashboards/pear-cider-by-erjan-solutions-automated.yaml`
- Modify: descriptions of `pca-certificate-face-value-by-day`, `pca-certificate-face-value-by-day-by-provider`, `pca-certificates-sent-by-hour`
- Test: `tests/test_dealer_dashboard.py`

**Interfaces:**
- Consumes: Task 2 card keys/labels; Task 1 card names.

- [ ] **Step 1: Verify the multi-card series key format for a no-breakout card** in Metabase source (`frontend/src/metabase/visualizations/lib/series.ts`, `getSeriesVizSettingsKey`, at the deployed version — see `docker-compose.yaml` image tag). Record the exact key strings for `dc-certificate-face-value-by-day`'s three series in the commit message body. If two cards emitting `face_value` would share a key, rename the total card's column to `foreign_face_value` (update Task 2 test/columns accordingly).

- [ ] **Step 2: Write failing dashboard tests**

```python
ATTACHED = {
    "dc-certificate-face-value-by-day": "pca-foreign-sales-face-value-by-day-total",
    "dc-certificate-face-value-by-day-by-provider": "pca-foreign-sales-face-value-by-day-others",
    "dc-certificates-sent-by-hour": "pca-foreign-certificates-sent-by-day",
}

@pytest.mark.parametrize("dc_key", sorted(ATTACHED))
def test_legacy_chart_stacks_foreign_series(dc_key):
    dc = {d["key"]: d for d in _dashcards()}[dc_key]
    assert dc["series"] == [ATTACHED[dc_key]]
    assert dc["visualization_settings"]["stackable.stack_type"] == "stacked"
    mapped = {m["parameter_id"] for m in dc["parameter_mappings"] if m.get("card") == ATTACHED[dc_key]}
    assert mapped == {"821ec3b1", "3f9a20c7"}
```

Update `test_foreign_sales_cards_on_dashboard`: `by_day` placement `("orders", 16, 0, 24, 8)`. Replace `test_legacy_card_notes_foreign_sales_are_missing`: for the three attached cards assert `"foreign-currency series"` in description; the other four in `LEGACY_WITHOUT_FOREIGN` keep `FOREIGN_NOTE`.

Note: `test_every_series_card_gets_every_filter_of_its_dashcard` requires the series card to get **every** filter of its dashcard — the by-provider dashcard maps Provider, which the Others card has no tag for. Exempt it: allow `mapped == own - {"5c1d7a3e"}` when the series card has no `provider` tag (use `_tags`).

- [ ] **Step 3: Run, expect FAIL**

Run: `.venv/bin/pytest tests/test_dealer_dashboard.py -q`

- [ ] **Step 4: Edit the dashboard**
- Each of the three dashcards: `series: [<key>]`, mappings for `821ec3b1`/`3f9a20c7` with `card: <key>`, `stackable.stack_type: stacked`, explicit `card.title` (= legacy card name), `series_settings` with multi-card keys from Step 1, each with bare `title` and the legacy card's existing colors; foreign series color `#A989C5`.
- Overview card: keep `graph.show_trendline: true` (fits RUB complete buckets only).
- Move `dc-foreign-sales-face-value-by-day` to `tab: orders, row: 16, col: 0`; shift every Orders dashcard with `row >= 16` by +8; every Overview dashcard with `row >= 17` by -8.
- Descriptions of the three legacy cards: replace the "not in this database — see …" sentence with "Foreign-currency dealer sales are added on the dashboard as a separate foreign-currency series from the dealer database."

- [ ] **Step 5: Run, expect PASS**

Run: `.venv/bin/pytest -q && make mbc-validate`
Expected: all pass (overlap test included).

- [ ] **Step 6: Commit** (with owner permission)

```bash
git add dashboards cards tests/test_dealer_dashboard.py
git commit -m "feat(dashboard): stack foreign-currency sales on legacy charts"
```

### Task 4: Apply and verify live

- [ ] **Step 1:** `./mbc diff` — expect: 3 cards created, ~16 renamed, 3 legacy descriptions, dashboard updated. No unexpected deletions of dashcards.
- [ ] **Step 2:** `./mbc apply` — only after the owner confirms in the same message.
- [ ] **Step 3:** Live check (Days 7, Granularity 1 day): Overview chart legend shows Complete buckets / Current bucket / Foreign currencies with set colors; the foreign total for the window equals the "Foreign-currency sales face value, ₽" scalar; by-provider shows Others; Certificates sent shows Foreign currencies with count = completed foreign orders in window; by-currency chart is on Orders under by-client; no "Dealer ·" on the dashboard. Fix series_settings keys if a color/title did not apply.
- [ ] **Step 4:** Commit `.state/<host>.yaml` (with owner permission): `git commit -m "chore(state): record foreign-series cards"`.
