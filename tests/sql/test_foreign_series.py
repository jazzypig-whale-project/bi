"""Scenario tests for the foreign-currency series attached to the legacy charts.

cards/pca-foreign-sales-face-value-by-day-total.yaml  - day, face_value (one series)
cards/pca-foreign-sales-face-value-by-day-others.yaml - day, provider ('Others'), face_value
cards/pca-foreign-certificates-sent-by-day.yaml       - hour, denomination ('Foreign currencies'), certificates
"""
import uuid

import pytest

from tests.sql.conftest import card_sql
from tests.sql.test_dealer_face_value import add_sale

pytestmark = pytest.mark.sql

TOTAL = "pca-foreign-sales-face-value-by-day-total"
OTHERS = "pca-foreign-sales-face-value-by-day-others"
COUNT = "pca-foreign-certificates-sent-by-day"
SBER = str(uuid.uuid4())


@pytest.fixture(autouse=True)
def clients(db):
    db.exec(f"INSERT INTO api_client VALUES ('{SBER}', 'sber')")


def run(db, key, days=3, granularity="1 day"):
    return db.rows(card_sql(key, days=days, granularity=granularity))


def nonzero_values(rows):
    return [f"{float(r[-1]):.2f}" for r in rows if float(r[-1]) != 0]


def test_total_converts_and_excludes_rub(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    add_sale(db, SBER, "USD", 20000, "81.83")
    assert nonzero_values(run(db, TOTAL)) == ["17985.23"]


def test_total_zero_filled_without_sales(db):
    rows = run(db, TOTAL, days=2)
    assert rows and all(float(r[-1]) == 0 for r in rows)


def test_others_label_is_constant(db):
    add_sale(db, SBER, "AED", 5000, "22.1")
    assert {r[1] for r in run(db, OTHERS, days=2)} == {"Others"}


def test_others_zero_filled_without_sales(db):
    rows = run(db, OTHERS, days=2)
    assert rows and {r[1] for r in rows} == {"Others"} and all(float(r[2]) == 0 for r in rows)


def test_count_counts_completed_foreign_orders(db):
    add_sale(db, SBER, "TRY", 100000, "1.6")
    add_sale(db, SBER, "TRY", 100000, "1.6")
    add_sale(db, SBER, "EUR", 100000, "95", status="FAILED")
    add_sale(db, SBER, "RUB", 100000, "1.0")
    rows = run(db, COUNT, days=2)
    assert sum(int(r[2]) for r in rows) == 2
    assert {r[1] for r in rows} == {"Foreign currencies"}


def test_count_zero_filled_without_sales(db):
    rows = run(db, COUNT, days=2)
    assert rows and {r[1] for r in rows} == {"Foreign currencies"} and all(r[2] == "0" for r in rows)


def test_hourly_buckets_align_with_legacy_origin(db):
    add_sale(db, SBER, "TRY", 100000, "1.6", days_ago=0.1)
    rows = run(db, TOTAL, days=1, granularity="1 hour")
    assert rows and all(r[0].endswith(":00:00") for r in rows)
    assert len(nonzero_values(rows)) == 1
