"""Scenario tests for the queue-time cards against a throwaway postgres.

cards/pca-order-queue-time-completed.yaml  - COMPLETED orders only
cards/pca-order-queue-time-all.yaml        - COMPLETED + FAILED + REJECTED (failure end = updated_at)
"""
import uuid

import pytest

from tests.sql.conftest import card_sql

pytestmark = pytest.mark.sql

COMPLETED_CARD = "pca-order-queue-time-completed"
ALL_CARD = "pca-order-queue-time-all"
ALFA = str(uuid.uuid4())
RAILLY = str(uuid.uuid4())


@pytest.fixture
def clients(db):
    db.exec(f"INSERT INTO api_client VALUES ('{ALFA}', 'alfa'), ('{RAILLY}', 'railly')")


def add_order(db, client, status, queue_s, age_days=1.0):
    """Order created `age_days` ago that spent `queue_s` seconds in the queue.

    COMPLETED gets completed_at; every other status only moves updated_at.
    """
    created = f"now() - interval '{age_days} days'"
    end = f"({created}) + interval '{queue_s} seconds'"
    completed = end if status == "COMPLETED" else "NULL"
    updated = end if status != "IN_QUEUE" else created
    db.exec(
        "INSERT INTO dealer_order (id, client_id, status, created_at, updated_at, completed_at) "
        f"VALUES ('{uuid.uuid4()}', '{client}', '{status}', {created}, {updated}, {completed})")


def stats(db, card, **kwargs):
    """Rows of the card, one per client."""
    return db.rows(f"SELECT * FROM ({card_sql(card, **kwargs)}) q")


def test_completed_known_durations(db, clients):
    for seconds in range(10, 101, 10):
        add_order(db, ALFA, "COMPLETED", seconds)
    # client, orders, min, p50, p90, max
    assert stats(db, COMPLETED_CARD, days=4, granularity="1 day") == [("alfa", "10", "10.0", "55.0", "91.0", "100.0")]


def test_completed_ignores_outside_window_in_flight_and_failed(db, clients):
    add_order(db, ALFA, "COMPLETED", 10)
    add_order(db, ALFA, "COMPLETED", 5000, age_days=10)   # outside the 4-day window
    add_order(db, ALFA, "FAILED", 900)
    add_order(db, ALFA, "IN_QUEUE", 0)
    add_order(db, ALFA, "IN_PROGRESS", 30)
    assert stats(db, COMPLETED_CARD, days=4, granularity="1 day") == [("alfa", "1", "10.0", "10.0", "10.0", "10.0")]


def test_client_filter_narrows(db, clients):
    add_order(db, ALFA, "COMPLETED", 10)
    add_order(db, RAILLY, "COMPLETED", 200)
    both = stats(db, COMPLETED_CARD, days=4, granularity="1 day")
    alfa = stats(db, COMPLETED_CARD, days=4, granularity="1 day", client="alfa")
    assert both == [("alfa", "1", "10.0", "10.0", "10.0", "10.0"), ("railly", "1", "200.0", "200.0", "200.0", "200.0")]
    assert alfa == [("alfa", "1", "10.0", "10.0", "10.0", "10.0")]


def test_all_uses_updated_at_for_failures_and_counts_them(db, clients):
    add_order(db, ALFA, "COMPLETED", 10)
    add_order(db, ALFA, "FAILED", 900)
    add_order(db, ALFA, "REJECTED", 20)
    add_order(db, ALFA, "IN_QUEUE", 0)
    # client, orders, failed, min, p50, p90, max
    assert stats(db, ALL_CARD, days=4, granularity="1 day") == [("alfa", "3", "2", "10.0", "20.0", "724.0", "900.0")]


def test_empty_window_returns_no_rows(db, clients):
    assert stats(db, COMPLETED_CARD, days=4, granularity="1 day") == []
