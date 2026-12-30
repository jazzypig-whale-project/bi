"""Repo invariants for the Top-ups tab split by top-up provider."""
import pytest

from tests.test_dealer_dashboard import _card, _dashcards, _sql

TWINS = ["pca-topups-in-progress-count", "pca-topups-in-progress-rub", "pca-topups-aging",
         "pca-topups-created-by-hour"]


@pytest.mark.parametrize("key", TWINS)
def test_pspay_twin_differs_only_by_provider(key):
    simplepay, pspay = _card(key), _card(key + "-pspay")
    assert "'simplepay'" in _sql(simplepay)
    assert _sql(pspay) == _sql(simplepay).replace("'simplepay'", "'pspay'")
    assert pspay["visualization_settings"] == simplepay["visualization_settings"]
    assert simplepay["name"].startswith("SimplePay") and pspay["name"].startswith("Pspay")
