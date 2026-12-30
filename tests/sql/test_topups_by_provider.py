"""Scenario tests for the Top-ups tab cards split by top-up provider."""
import uuid

import pytest

from tests.sql.conftest import card_sql

pytestmark = pytest.mark.sql

AMOUNT = "pca-topups-completed-amount-by-provider"
CREATED = "pca-topups-created-by-hour"
AGING = "pca-topups-aging"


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


def test_amount_orders_series_with_other_providers_last(db):
    add_payout(db, "mts", "COMPLETED", 400)
    providers = [provider for _, provider, _ in run(db, AMOUNT)]
    assert providers == ["SimplePay", "Pspay", "mts"] * 4


def test_amount_buckets_by_moscow_day(db):
    # 00:30 Moscow is still the previous day in UTC.
    yesterday = "date_trunc('day', now() AT TIME ZONE 'Europe/Moscow') - interval '1 day'"
    add_payout(db, "simplepay", "COMPLETED", 500)
    db.exec(f"UPDATE topup_payout SET credited_at = ({yesterday} + interval '30 minutes') AT TIME ZONE 'Europe/Moscow'")
    [(expected,)] = db.rows(f"SELECT {yesterday}")
    assert [day for day, _, amount in run(db, AMOUNT) if int(amount)] == [expected]


def test_amount_ignores_a_provider_paid_only_before_the_window(db):
    add_payout(db, "mts", "COMPLETED", 400, created="10 days")
    assert amounts(run(db, AMOUNT)) == {"SimplePay": 0, "Pspay": 0}


def created_totals(db, key):
    return tuple(sum(int(row[i]) for row in run(db, key)) for i in range(1, 7))


def test_created_splits_a_failed_over_topup(db):
    message = add_payout(db, "simplepay", "EXHAUSTED", 700)
    add_payout(db, "pspay", "COMPLETED", 700, message=message)
    # in_progress, completed, passed_on, refused, problem, total_rub
    assert created_totals(db, CREATED) == (0, 0, 1, 0, 0, 0)
    assert created_totals(db, CREATED + "-pspay") == (0, 1, 0, 0, 0, 700)


def test_created_shows_the_last_exhausted_provider_as_problem(db):
    message = add_payout(db, "simplepay", "EXHAUSTED", 700)
    add_payout(db, "pspay", "EXHAUSTED", 700, message=message)
    assert created_totals(db, CREATED) == (0, 0, 1, 0, 0, 0)
    assert created_totals(db, CREATED + "-pspay") == (0, 0, 0, 0, 1, 700)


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
