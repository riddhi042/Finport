import pytest

from src import risk
from tests.helpers import pay


def score(amount=50, currency="USD", country="US", prior=None):
    return risk.assess(amount, currency, country, 14, prior)


def test_small_domestic_payment_is_approved():
    r = score()
    assert r["decision"] == "approve"
    assert r["rule_points"] == 0
    assert r["risk_score"] == 0
    assert "below the range the model was trained on" in r["reasons"][0]


def test_cross_border_plus_foreign_currency_adds_20_rule_points():
    r = score(currency="EUR", country="DE")
    assert r["rule_points"] == 20
    assert r["decision"] == "approve"  # 20 points is below the rule review threshold of 40
    assert any("Cross-border" in x for x in r["reasons"])
    assert any("Foreign currency" in x for x in r["reasons"])


@pytest.mark.parametrize("currency,country,points", [
    ("USD", "DE", 10),   # cross-border only
    ("EUR", "US", 10),   # foreign currency only
    ("EUR", None, 10),   # unknown payer country is not treated as cross-border
])
def test_each_rule_adds_10_points(currency, country, points):
    assert score(currency=currency, country=country)["rule_points"] == points


HISTORY = [100.0, 100.0, 100.0, 100.0, 100.0]  # median 100


def test_history_rule_below_threshold_adds_nothing():
    r = score(400, prior=HISTORY)  # 4x
    assert r["rule_points"] == 0
    assert r["decision"] == "approve"


def test_history_rule_gives_review_at_6x_median():
    r = score(600, prior=HISTORY)
    assert r["rule_points"] == 50
    assert r["decision"] == "review"
    assert any("6x this merchant's median" in x for x in r["reasons"])


def test_history_rule_gives_hold_at_12x_median():
    r = score(1200, prior=HISTORY)
    assert r["rule_points"] == 80
    assert r["decision"] == "hold"
    assert any("12x this merchant's median" in x for x in r["reasons"])


def test_fewer_than_3_history_items_gives_no_history_points():
    for prior in (None, [], [100.0], [100.0, 100.0]):
        r = score(1200, prior=prior)
        assert r["rule_points"] == 0, prior
        assert r["decision"] == "approve", prior
        assert not any("median" in x for x in r["reasons"])


def test_exactly_3_history_items_is_enough():
    r = score(1200, prior=[100.0, 100.0, 100.0])
    assert r["rule_points"] == 80
    assert r["decision"] == "hold"


def test_history_ignores_zero_and_missing_amounts():
    r = score(1200, prior=[100.0, 100.0, 0, None])  # only 2 usable items
    assert r["rule_points"] == 0


def test_model_scores_payments_at_or_above_the_minimum_amount():
    r = score(20000)
    assert r["model_version"] == risk.VERSION
    assert 0 <= r["model_rank"] <= 100
    assert r["reasons"][0].startswith("Model rank")


# The same rules, end to end: history comes from the stored assessments.
def test_history_is_built_from_stored_assessments(client):
    for i in range(3):
        pay(client, 100, capture_id=f"h{i}")
    assert pay(client, 600, capture_id="x6").json()["decision"] == "review"
    assert pay(client, 1200, capture_id="x12").json()["decision"] == "hold"


@pytest.mark.parametrize("amount,decision,status", [
    (100, "approve", "auto_approved"),
    (600, "review", "pending_review"),
    (1200, "hold", "blocked"),
])
def test_action_status_follows_decision(client, history, amount, decision, status):
    body = pay(client, amount, capture_id="cap-1").json()
    assert body["decision"] == decision
    assert body["action_status"] == status
    assert body["acted_at"] is None
    assert body["authorization_id"] is None and body["action"] is None
