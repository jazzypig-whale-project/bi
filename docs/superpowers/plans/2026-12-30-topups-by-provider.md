# Top-ups Tab Split by Provider Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Top-ups tab shows SimplePay and Pspay stats separately and opens with a daily completed amount chart split by provider.

**Architecture:** Cards whose colours are free get a provider breakout or one column per provider. Cards already coloured by status or age, and the scalar tiles, become twins: the existing key is SimplePay, a new `-pspay` key is Pspay. The dashboard file then lays them out.

**Tech Stack:** Metabase v0.60.7 native SQL (PostgreSQL) in YAML, `mbc`, pytest with a throwaway `postgres:16` container.

**Spec:** `docs/superpowers/specs/2026-12-30-topups-by-provider-design.md`

## Global Constraints

- Every card reads database 2, table `topup_payout`, collection `pear-cider-automated`. Read-only.
- Provider labels: `simplepay` is `SimplePay`, `pspay` is `Pspay`, anything else is its raw code.
- Provider colours: SimplePay `#509EE3`, Pspay `#A989C5`.
- **Passed on** (label `Passed to next provider`, colour `#949AAB`), for a row `t`: `t.status = 'SUPERSEDED'`, or `t.status IN ('REFUSED', 'EXHAUSTED', 'FAILED')` and a row `n` exists with `n.message_id = t.message_id AND n.id > t.id AND n.provider_code <> t.provider_code`. Check it before any other status grouping.
- Time charts keep the `days` and `granularity` tags and the existing Europe/Moscow `date_bin` spine. Every template tag in a new card gets a fresh UUID.
- `created_at`, `updated_at` and `credited_at` are `timestamptz`; keep the `-- tz-ok:` comment where a card has one, and add it where the linter asks.
- Rewrite each changed card's `description` and SQL comments to match its new meaning.
- English only. Commit, push and `./mbc apply` only with the owner's explicit permission in the same message; without it, skip the commit steps and leave the changes in the working tree.
- Prefix shell commands with `unset HTTP_PROXY HTTPS_PROXY NO_PROXY;`.

## Review Focus

- A provider with no completions in the window: percentiles show an empty cell, not an error or a missing row (Task 3).
- A third provider starts paying: it appears in the daily amount and status charts under its code (Tasks 1, 3).
- A top-up created before the window but credited inside it counts in the daily amount (Task 1).
- The aging card's `OR` condition must not leak the other provider's rows (Task 2).
- An attempt that failed with no later provider stays a problem, not "passed on" (Task 2).

---

### Task 1: Daily completed amount by provider

**Files:**
- Create: `cards/pca-topups-completed-amount-by-provider.yaml`
- Modify: `tests/sql/schema.sql`
- Test: `tests/sql/test_topups_by_provider.py`

**Interfaces:**
- Consumes: `card_sql(card_key, days, granularity)` and the `db` fixture from `tests/sql/conftest.py`.
- Produces: card output `day, provider, amount`; test helpers `add_payout` and `run` for Tasks 2 and 3.

- [ ] **Step 1: Add the table to `tests/sql/schema.sql`**

`topup_payout` with the columns the cards read, types from orchestrator V51 and V90: `id bigserial PRIMARY KEY`, `message_id uuid NOT NULL`, `amount bigint NOT NULL`, `provider_code text NOT NULL`, `status text NOT NULL`, `created_at timestamptz NOT NULL DEFAULT now()`, `updated_at timestamptz NOT NULL DEFAULT now()`, `credited_at timestamptz NULL`, `UNIQUE (message_id, provider_code)`. Name the migrations in the file header.

- [ ] **Step 2: Write the failing tests**

```python
"""Scenario tests for the Top-ups tab cards split by top-up provider."""
import uuid

import pytest

from tests.sql.conftest import card_sql

pytestmark = pytest.mark.sql

AMOUNT = "pca-topups-completed-amount-by-provider"


def add_payout(db, provider, status, amount=1000, message=None, created="1 hour", minutes=10):
    """One attempt created `created` ago; its last touch (and credit, if COMPLETED) is `minutes` later."""
    message = message or str(uuid.uuid4())
    start = f"now() - interval '{created}'"
    end = f"{start} + interval '{minutes} minutes'"
    credited = end if status == "COMPLETED" else "NULL"
    db.exec(
        "INSERT INTO topup_payout (message_id, amount, provider_code, status, created_at, updated_at, credited_at) "
        f"VALUES ('{message}', {amount}, '{provider}', '{status}', {start}, {end}, {credited})")
    return message


def run(db, key, days=3, granularity="1 day"):
    return db.rows(card_sql(key, days=days, granularity=granularity))


def amounts(rows):
    totals = {}
    for _, provider, amount in rows:
        totals[provider] = totals.get(provider, 0) + int(amount)
    return totals


def test_amount_counts_failed_over_topup_once_under_the_payer(db):
    message = add_payout(db, "simplepay", "EXHAUSTED", 700)
    add_payout(db, "pspay", "COMPLETED", 700, message=message)
    add_payout(db, "simplepay", "COMPLETED", 300)
    add_payout(db, "simplepay", "PARKED", 900)
    assert amounts(run(db, AMOUNT)) == {"SimplePay": 300, "Pspay": 700}


def test_amount_is_zero_filled_for_both_providers(db):
    rows = run(db, AMOUNT)
    assert len(rows) == 8 and amounts(rows) == {"SimplePay": 0, "Pspay": 0}


def test_amount_uses_credit_time_not_creation_time(db):
    add_payout(db, "simplepay", "COMPLETED", 500, created="10 days", minutes=10 * 24 * 60 - 60)
    assert amounts(run(db, AMOUNT))["SimplePay"] == 500


def test_amount_shows_a_new_provider_by_code(db):
    add_payout(db, "mts", "COMPLETED", 400)
    assert amounts(run(db, AMOUNT)) == {"SimplePay": 0, "Pspay": 0, "mts": 400}
```

- [ ] **Step 3: Run them and see them fail**

Run: `.venv/bin/pytest tests/sql/test_topups_by_provider.py --quiet`
Expected: FAIL, the card file does not exist.

- [ ] **Step 4: Create the card**

Name `Completed top-ups over time by provider, ₽`, display `bar`. SQL: spine × (SimplePay, Pspay, plus any other label completed in the window), left join of `COMPLETED` rows bucketed by `credited_at`, `COALESCE(sum(amount), 0)::bigint AS amount`. Settings: dimensions `day, provider`, metric `amount`, `stackable.stack_type: stacked`, `graph.show_values: true`, `graph.show_stack_values: total` (key confirmed in Metabase v0.60.7 `frontend/src/metabase/visualizations/lib/settings/graph.ts:537`), y title `Completed top-ups, ₽`, suffix ` ₽` with 0 decimals, provider colours in `series_settings`.

- [ ] **Step 5: Run the tests again, then `make mbc-validate`**

Expected: 4 passed; validation reports no problems.

- [ ] **Step 6: Commit** (with permission): `feat(cards): completed top-up amount over time by provider`

---

### Task 2: Twin cards for in progress, aging and created

**Files:**
- Modify: `cards/pca-topups-in-progress-count.yaml`, `cards/pca-topups-in-progress-rub.yaml`, `cards/pca-topups-aging.yaml`, `cards/pca-topups-created-by-hour.yaml`
- Create: the same four names with the suffix `-pspay`
- Test: `tests/sql/test_topups_by_provider.py`, `tests/test_topups_dashboard.py` (new)

**Interfaces:**
- Consumes: `add_payout`, `run` from Task 1.
- Produces: eight cards; created cards return `hour, in_progress, completed, passed_on, refused, problem, total_rub`.

- [ ] **Step 1: Write the failing tests**

In `tests/sql/test_topups_by_provider.py`:

```python
CREATED = "pca-topups-created-by-hour"
AGING = "pca-topups-aging"


def created_totals(db, key):
    return tuple(sum(int(row[i]) for row in run(db, key)) for i in range(1, 7))


def test_created_splits_a_failed_over_topup(db):
    message = add_payout(db, "simplepay", "EXHAUSTED", 700)
    add_payout(db, "pspay", "COMPLETED", 700, message=message)
    # in_progress, completed, passed_on, refused, problem, total_rub
    assert created_totals(db, CREATED) == (0, 0, 1, 0, 0, 0)
    assert created_totals(db, CREATED + "-pspay") == (0, 1, 0, 0, 0, 700)


def test_created_keeps_unrescued_attempts_out_of_passed_on(db):
    add_payout(db, "simplepay", "EXHAUSTED", 100)
    add_payout(db, "simplepay", "PARKED", 200)
    add_payout(db, "simplepay", "REFUSED", 400)
    add_payout(db, "simplepay", "PENDING_POLL", 800)
    add_payout(db, "simplepay", "SUPERSEDED", 1600)
    assert created_totals(db, CREATED) == (1, 0, 1, 1, 2, 1100)


@pytest.mark.parametrize("suffix, count, rub", [("", "2", "300"), ("-pspay", "1", "400")])
def test_in_progress_tiles_count_their_provider(db, suffix, count, rub):
    add_payout(db, "simplepay", "PENDING_POLL", 100)
    add_payout(db, "simplepay", "CREATE_RETRY", 200)
    add_payout(db, "pspay", "PENDING_POLL", 400)
    add_payout(db, "pspay", "PARKED", 800)
    assert run(db, "pca-topups-in-progress-count" + suffix) == [(count,)]
    assert run(db, "pca-topups-in-progress-rub" + suffix) == [(rub,)]


def test_aging_does_not_leak_the_other_provider(db):
    add_payout(db, "simplepay", "PENDING_POLL", created="2 days")
    add_payout(db, "simplepay", "COMPLETED", created="2 days", minutes=2 * 24 * 60 - 60)
    assert run(db, AGING) != []
    assert run(db, AGING + "-pspay") == []
```

In `tests/test_topups_dashboard.py`, with `_card`, `_sql`, `_dashcards` imported from `tests.test_dealer_dashboard`:

```python
TWINS = ["pca-topups-in-progress-count", "pca-topups-in-progress-rub", "pca-topups-aging",
         "pca-topups-created-by-hour"]


@pytest.mark.parametrize("key", TWINS)
def test_pspay_twin_differs_only_by_provider(key):
    simplepay, pspay = _card(key), _card(key + "-pspay")
    assert "'simplepay'" in _sql(simplepay)
    assert _sql(pspay) == _sql(simplepay).replace("'simplepay'", "'pspay'")
    assert pspay["visualization_settings"] == simplepay["visualization_settings"]
    assert simplepay["name"].startswith("SimplePay") and pspay["name"].startswith("Pspay")
```

- [ ] **Step 2: Run both files and see the new tests fail**

Run: `.venv/bin/pytest tests/sql/test_topups_by_provider.py tests/test_topups_dashboard.py --quiet`
Expected: the new tests FAIL, Task 1 tests pass.

- [ ] **Step 3: Change the four cards and add their twins**

Add `provider_code = 'simplepay'` to each; in the aging card put the existing `OR` in parentheses. Created card: one row per attempt instead of per message, add `passed_on` (title `Passed to next provider`) after `completed`, and exclude both `refused` and `passed_on` from `total_rub`. `SPLIT` stays in `in_progress`; `EXHAUSTED`, `FAILED` and `PARKED` that are not passed on are `problem`. Write provider names in SQL comments neutrally, so that twins differ only by the literal.

Names, with `Pspay` for the twin: `SimplePay: top-ups in progress (count)`, `SimplePay: top-ups in progress, ₽`, `SimplePay: top-ups in progress, aging`, `SimplePay: top-ups created over time`.

- [ ] **Step 4: Run both files again, then `make mbc-validate`**

Expected: all pass; no problems.

- [ ] **Step 5: Commit** (with permission): `feat(cards): SimplePay and Pspay twins of the top-up cards`

---

### Task 3: Status, percentiles and completion time by provider

**Files:**
- Modify: `cards/pca-topups-by-status.yaml`, `cards/pca-topup-completion-time-percentiles.yaml`, `cards/pca-topup-completion-time-over-time.yaml`
- Test: `tests/sql/test_topups_by_provider.py`

**Interfaces:**
- Consumes: `add_payout`, `run` from Task 1.
- Produces: status card returns `status, provider, payout_rows` and gains the tag `days` (number, default `'7'`); percentiles return `percentile, "SimplePay", "Pspay"`; completion time returns `at, simplepay_p50_min, simplepay_p90_min, pspay_p50_min, pspay_p90_min, simplepay_completed, pspay_completed`.

- [ ] **Step 1: Write the failing tests**

```python
def test_status_window_keeps_old_parked_and_drops_old_completed(db):
    add_payout(db, "simplepay", "PARKED", created="60 days")
    add_payout(db, "simplepay", "COMPLETED", created="60 days")
    message = add_payout(db, "simplepay", "FAILED")
    add_payout(db, "pspay", "COMPLETED", message=message)
    add_payout(db, "mts", "COMPLETED")
    assert sorted(run(db, "pca-topups-by-status")) == [
        ("Completed", "Pspay", "1"), ("Completed", "mts", "1"),
        ("Parked for manual triage", "SimplePay", "1"), ("Passed to next provider", "SimplePay", "1")]


def test_percentiles_have_a_column_per_provider(db):
    add_payout(db, "simplepay", "COMPLETED", minutes=2)
    assert run(db, "pca-topup-completion-time-percentiles") == [
        (p, "2m 0s", "") for p in ("p50", "p75", "p90", "p95", "p99")]


def test_completion_time_is_split_by_provider(db):
    add_payout(db, "simplepay", "COMPLETED", minutes=2)
    add_payout(db, "pspay", "COMPLETED", minutes=8)
    rows = run(db, "pca-topup-completion-time-over-time")
    assert len(rows) == 4
    # max per column: the two credits may fall into different buckets around midnight
    assert tuple(max(r[i] for r in rows) for i in range(1, 7)) == ("2.0", "2.0", "8.0", "8.0", "1", "1")
```

- [ ] **Step 2: Run them and see them fail**

Run: `.venv/bin/pytest tests/sql/test_topups_by_provider.py --quiet`
Expected: the three new tests FAIL.

- [ ] **Step 3: Change the three cards**

- Status: name `Top-ups by current status and provider`. Keep rows with status `CREATE_RETRY`, `PENDING_POLL` or `PARKED` at any age, others only with `created_at >= now() - ({{days}} * INTERVAL '1 day')`. Passed-on rows use the common label; the rest keep today's labels. Dimensions `status, provider`, not stacked, provider colours.
- Percentiles: keep today's duration format; a provider without completions gives NULL cells.
- Completion time: p50 and p90 as lines on the left axis, completions as bars on the right. SimplePay and Pspay lines use the provider colours, p90 lines get `line.style: dashed`; bars are `#C6DEF5` and `#DDCFE9`. Titles: `SimplePay p50`, `SimplePay p90`, `SimplePay completions`, and the same for Pspay. The description says p99 is in the percentiles table and that Pspay's clock starts when it receives the top-up.

- [ ] **Step 4: Run the tests again, then `make mbc-validate`**

Expected: all pass; no problems.

- [ ] **Step 5: Commit** (with permission): `feat(cards): split top-up status and completion time by provider`

---

### Task 4: Top-ups tab layout

**Files:**
- Modify: `dashboards/pear-cider-by-erjan-solutions-automated.yaml` (tab `topups` only)
- Test: `tests/test_topups_dashboard.py`

**Interfaces:**
- Consumes: all cards above. Parameter ids: Days `821ec3b1`, Granularity `3f9a20c7`.

- [ ] **Step 1: Write the failing test**

```python
BOTH = {"821ec3b1", "3f9a20c7"}
# card: (row, col, size_x, size_y), mapped filters
LAYOUT = {
    "pca-topups-completed-amount-by-provider": ((0, 0, 24, 8), BOTH),
    "pca-topups-in-progress-count": ((9, 0, 6, 3), set()),
    "pca-topups-in-progress-rub": ((9, 6, 6, 3), set()),
    "pca-topups-in-progress-count-pspay": ((9, 12, 6, 3), set()),
    "pca-topups-in-progress-rub-pspay": ((9, 18, 6, 3), set()),
    "pca-topups-created-by-hour": ((13, 0, 12, 7), BOTH),
    "pca-topups-created-by-hour-pspay": ((13, 12, 12, 7), BOTH),
    "pca-topups-aging": ((21, 0, 12, 9), BOTH),
    "pca-topups-aging-pspay": ((21, 12, 12, 9), BOTH),
    "pca-topups-by-status": ((30, 0, 24, 9), {"821ec3b1"}),
    "pca-topup-completion-time-percentiles": ((39, 0, 12, 6), {"821ec3b1"}),
    "pca-topup-completion-time-over-time": ((39, 12, 12, 6), BOTH),
    "pca-provider-deposit-total": ((46, 0, 12, 3), set()),
    "pca-provider-deposits": ((49, 0, 24, 6), set()),
}


def test_topups_tab_layout_and_filters():
    actual = {
        dc["card"]: ((dc["row"], dc["col"], dc["size_x"], dc["size_y"]),
                     {m["parameter_id"] for m in dc["parameter_mappings"]})
        for dc in _dashcards() if dc["tab"] == "topups" and dc.get("card")}
    assert actual == LAYOUT
```

- [ ] **Step 2: Run it and see it fail**

Run: `.venv/bin/pytest tests/test_topups_dashboard.py --quiet`
Expected: the layout test FAILS.

- [ ] **Step 3: Lay out the tab**

Keep existing dashcard keys; a new dashcard's key is its card key with `dc-` in place of `pca-`. Headings: Live state at row 8, Volume at 12, Status at 20, Provider deposits at 45.

- [ ] **Step 4: Verify everything**

Run the offline and SQL suites at the same time, then the timing test alone so that its measurement stays reliable:

```bash
.venv/bin/pytest --quiet -m "not sql and not sql_perf" & offline=$!
.venv/bin/pytest --quiet -m "sql and not sql_perf" & sql=$!
wait "$offline"; offline_status=$?
wait "$sql"; sql_status=$?
echo "offline=$offline_status sql=$sql_status"
.venv/bin/pytest --quiet -m sql_perf
```

Expected: `offline=0 sql=0`, and the timing test passes (its existing over-target warning is known). Then `make mbc-validate`, `make check-english`, and `./mbc diff`: exit code 2, listing only the five new cards, the seven changed cards and the dashboard.

- [ ] **Step 5: Commit** (with permission): `feat(dashboard): split the Top-ups tab by provider`

- [ ] **Step 6: Publish** (with permission): `./mbc apply`, commit the updated `.state/` file, then check the live tab: both providers show, the filters work, and the daily chart prints one total per bar.
