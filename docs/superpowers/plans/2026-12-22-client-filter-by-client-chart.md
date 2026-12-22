# Client Filter on the By-Client Chart Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Client filter narrows "Certificate face value over time by client, ₽" on the Orders tab.

**Architecture:** The dealer card gets an optional `client` template tag, applied in both branches of its `o` CTE. The dashcard maps the existing Client parameter to that tag.

**Tech Stack:** Metabase native SQL (PostgreSQL) in YAML, `mbc`, pytest with a throwaway `postgres:16` container.

**Spec:** `docs/superpowers/specs/2026-12-22-client-filter-by-client-chart-design.md`

## Global Constraints

- Clause, verbatim: `[[AND c.name = {{client}}]]`. An empty filter keeps today's result.
- Client parameter id: `caf7031c`. Its value list does not change.
- The archived legacy card and other Orders tab charts do not change.
- Commit, push and `./mbc apply` only with the owner's explicit permission in the same message.
- Prefix shell commands with `unset HTTP_PROXY HTTPS_PROXY NO_PROXY;`.

## Review Focus

- Client with bulk packs only: its "Bulk — …" series still shows (tested in Task 1).
- Client with no sales in the window: no rows, no SQL error (tested in Task 1).
- Another client's bulk packs must not leak through the filter (tested in Task 1).

---

### Task 1: Client filter on the card and the dashcard

**Files:**
- Modify: `cards/pca-certificate-face-value-by-day-by-client-dealer.yaml`
- Modify: `dashboards/pear-cider-by-erjan-solutions-automated.yaml` (`dc-certificate-face-value-by-day-by-client-dealer`)
- Test: `tests/sql/test_dealer_face_value.py`, `tests/test_dealer_dashboard.py`

**Interfaces:**
- Consumes: `card_sql(card_key, days, granularity, client=None)` from `tests/sql/conftest.py`; it already handles the optional clause.
- Produces: template tag `client` on the card.

- [ ] **Step 1: Write the failing SQL tests**

In `tests/sql/test_dealer_face_value.py`, change the helper to `by_client(db, days=2, client=None)` and pass `client` to `card_sql`. Add:

```python
def add_pack(db, client_id, face_minor, quantity):
    pack, line = uuid.uuid4(), uuid.uuid4()
    db.exec(
        f"INSERT INTO dealer_pack VALUES ('{pack}', '{client_id}', 'DELIVERED', now() - interval '0.5 days'); "
        f"INSERT INTO dealer_pack_line VALUES ('{line}', '{pack}', {face_minor}, 'RUB', {quantity})")


def test_client_filter_narrows_orders_and_bulk(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_sale(db, RAILLY, "RUB", 200000, "1.0")
    add_pack(db, SBER, 5000, 2)
    add_pack(db, RAILLY, 5000, 4)
    assert sorted(values(by_client(db, client="sber"))) == [("Bulk — Sber", "100.00"), ("Sber", "1000.00")]
    assert len(by_client(db)) == 4


def test_client_filter_keeps_bulk_only_client(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_pack(db, RAILLY, 5000, 4)
    assert values(by_client(db, client="railly")) == [("Bulk — Railly", "200.00")]


def test_client_filter_without_sales_returns_no_rows(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    assert by_client(db, client="railly") == []
```

- [ ] **Step 2: Write the failing dashboard test**

In `tests/test_dealer_dashboard.py`, add:

```python
CLIENT_FILTER = "caf7031c"


def test_by_client_dashcard_maps_client_filter():
    dc = next(d for d in _dashcards() if d["key"] == "dc-certificate-face-value-by-day-by-client-dealer")
    targets = {m["parameter_id"]: m["target"] for m in dc["parameter_mappings"]}
    assert targets[CLIENT_FILTER] == ["variable", ["template-tag", "client"]]
    assert "client" in _tags(_card(dc["card"]))
```

`test_dealer_twin_follows_conventions` requires a twin's tags to equal its legacy card's tags. Add next to `LEGACY_OF`:

```python
# Tags a twin has on top of its archived legacy counterpart.
TWIN_ONLY_TAGS: dict[str, set[str]] = {
    "pca-certificate-face-value-by-day-by-client-dealer": {"client"},
}
```

and change its last assertion to `assert _tags(twin) == _tags(legacy) | TWIN_ONLY_TAGS.get(key, set())`.

- [ ] **Step 3: Run the tests to verify they fail**

Run: `.venv/bin/pytest tests/sql/test_dealer_face_value.py tests/test_dealer_dashboard.py`
Expected: the three new SQL tests, the new mapping test and the by-client twin convention case FAIL; the rest PASS. SQL tests must run, not skip.

- [ ] **Step 4: Edit the card**

- Add the clause as the last `WHERE` condition of the `dealer_order` branch and of the `dealer_pack` branch.
- Add template tag `client`: a new UUID `id`, `name: client`, `display-name: Client`, `type: text`, `default: null` (same shape as in `cards/pca-order-queue-time-completed.yaml`).
- Append to `description`: `The Client filter narrows it to one client by api_client name, bulk series included; empty means every client.`

- [ ] **Step 5: Edit the dashcard**

Add a mapping of `caf7031c` to `variable` / `template-tag` / `client`, in the same form as on `dc-order-queue-time-completed`.

- [ ] **Step 6: Verify**

Run: `.venv/bin/pytest` — expected: all PASS.
Run: `make mbc-validate` — expected: no problems.
Run: `./mbc diff` — expected: exit 2, changes only in this card and this dashboard.

- [ ] **Step 7: Commit (only with the owner's permission)**

Stage the four files, the spec and this plan. Message: `fix(cards): apply Client filter to face value by client chart`.

### Task 2: Publish and check live (only with the owner's permission)

- [ ] **Step 1:** Run `./mbc diff` again. Stop if it shows anything beyond Task 1: `apply` replaces all dashcards.
- [ ] **Step 2:** Run `./mbc apply`, then `./mbc diff`. Expected: `No changes.`
- [ ] **Step 3:** On the Orders tab, pick `sber`: only Sber series remain. Clear the filter: every client is back.
- [ ] **Step 4:** If `.state/` changed, commit it, with permission.
