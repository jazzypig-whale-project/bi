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
