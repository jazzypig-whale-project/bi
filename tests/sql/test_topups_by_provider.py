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
