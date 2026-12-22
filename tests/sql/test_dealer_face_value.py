"""Scenario tests for the dealer face-value cards (rubles at the quote's frozen rate).

cards/pca-certificate-face-value-by-day-by-client-dealer.yaml - by client, foreign orders converted
cards/pca-foreign-sales-face-value-window.yaml                - scalar, foreign orders only
cards/pca-foreign-sales-face-value-by-day.yaml                - by day and currency, foreign only
"""
import uuid

import pytest

from tests.sql.conftest import card_sql

pytestmark = pytest.mark.sql

BY_CLIENT = "pca-certificate-face-value-by-day-by-client-dealer"
WINDOW = "pca-foreign-sales-face-value-window"
BY_DAY = "pca-foreign-sales-face-value-by-day"
SBER = str(uuid.uuid4())
RAILLY = str(uuid.uuid4())


@pytest.fixture(autouse=True)
def clients(db):
    db.exec(f"INSERT INTO api_client VALUES ('{SBER}', 'sber'), ('{RAILLY}', 'railly')")


def add_sale(db, client_id, currency, face_minor, rate, days_ago=0.5, status="COMPLETED"):
    """Quote at `rate` plus an order of `face_minor` minor units completed `days_ago` days ago."""
    quote = uuid.uuid4()
    when = f"now() - interval '{days_ago} days'"
    db.exec(
        f"INSERT INTO quote VALUES ('{quote}', {rate}); "
        "INSERT INTO dealer_order (id, client_id, status, created_at, updated_at, completed_at, "
        "quote_id, face_amount, face_currency) "
        f"VALUES ('{uuid.uuid4()}', '{client_id}', '{status}', {when}, {when}, {when}, "
        f"'{quote}', {face_minor}, '{currency}')")


def by_client(db, days=2, client=None):
    return db.rows(
        f"SELECT day, client, round(face_value, 2) FROM ({card_sql(BY_CLIENT, days=days, granularity='1 day', client=client)}) q "
        "WHERE face_value <> 0 ORDER BY 1, 2")


def values(rows):
    return [row[1:] for row in rows]


def test_rub_order_unchanged(db):
    add_sale(db, SBER, "RUB", 150000, "1.0")
    assert values(by_client(db)) == [("Sber", "1500.00")]


def test_foreign_order_merges_into_client_series(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    rows = by_client(db)
    assert values(rows) == [("Sber", "2619.23")]
    assert "TRY" not in rows[0][1]


def test_rate_is_per_quote(db):
    add_sale(db, SBER, "PLN", 3000, "19.9869065018", days_ago=0.5)
    add_sale(db, SBER, "PLN", 3000, "20.0226936852", days_ago=1.5)
    assert sorted(r[2] for r in by_client(db)) == ["599.61", "600.68"]


def test_non_completed_ignored(db):
    add_sale(db, SBER, "TRY", 100000, "1.6192324013", status="REJECTED")
    assert by_client(db) == []


def test_foreign_pack_line_stays_unconverted(db):
    pack, line = uuid.uuid4(), uuid.uuid4()
    db.exec(
        f"INSERT INTO dealer_pack VALUES ('{pack}', '{SBER}', 'DELIVERED', now() - interval '0.5 days'); "
        f"INSERT INTO dealer_pack_line VALUES ('{line}', '{pack}', 5000, 'EUR', 2)")
    assert values(by_client(db)) == [("Bulk — Sber (EUR, unconverted)", "100.00")]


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


def window(db, days=7):
    return db.rows(card_sql(WINDOW, days=days, granularity="1 day"))


def test_window_sums_foreign_only(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    add_sale(db, RAILLY, "AED", 10000, "22.5844453106")
    assert window(db) == [("3878",)]


def test_window_respects_days(db):
    add_sale(db, SBER, "TRY", 100000, "1.6192324013", days_ago=10)
    assert window(db, days=7) == [("0",)]


def test_window_zero_when_none(db):
    assert window(db) == [("0",)]


def by_day(db, days=3):
    return db.rows(
        f"SELECT day, currency, round(face_value, 2) FROM ({card_sql(BY_DAY, days=days, granularity='1 day')}) q "
        "ORDER BY 2, 1")


def test_by_day_splits_by_currency(db):
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    add_sale(db, RAILLY, "AED", 10000, "22.5844453106")
    rows = [(r[1], r[2]) for r in by_day(db) if r[2] != "0.00"]
    assert rows == [("AED", "2258.44"), ("TRY", "1619.23")]


def test_by_day_zero_fills(db):
    add_sale(db, SBER, "TRY", 100000, "1.6192324013")
    rows = by_day(db, days=3)
    assert len(rows) == 4
    assert [r[2] for r in rows if r[2] != "0.00"] == ["1619.23"]


def test_by_day_excludes_rub(db):
    add_sale(db, SBER, "RUB", 100000, "1.0")
    assert by_day(db) == []
