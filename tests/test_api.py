import sqlite3

import pytest
from fastapi.testclient import TestClient

from src import assess
from src.main import app
from tests.helpers import pay


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_paypal_routes_are_gone(client):
    assert client.post("/webhook", json={}).status_code in (404, 405)
    assert client.get("/events").status_code == 404


def test_assess_response_keeps_the_scoring_fields(client):
    body = pay(client, 50, capture_id="cap-1", order_id="ord-1").json()
    for key in ("risk_score", "decision", "model_rank", "model_raw_score",
                "rule_points", "reasons", "model_version"):
        assert key in body
    assert isinstance(body["reasons"], list)
    assert body["order_id"] == "ord-1"


def test_assessments_lists_newest_first(client):
    pay(client, 50, capture_id="a")
    pay(client, 51, capture_id="b")
    rows = client.get("/assessments").json()
    assert [r["capture_id"] for r in rows] == ["b", "a"]


def test_currency_and_country_are_normalised_to_upper_case(client):
    body = pay(client, 50, currency="eur", payer_country="de").json()
    assert body["currency"] == "EUR"
    assert body["payer_country"] == "DE"
    assert body["rule_points"] == 20


def test_country_can_be_null_or_omitted(client):
    assert pay(client, 50, payer_country=None).status_code == 200
    res = client.post("/assess", json={"amount": 50, "hour": 14})
    assert res.status_code == 200


@pytest.mark.parametrize("field,value", [
    ("amount", 0), ("amount", -5), ("amount", "abc"), ("amount", None),
    ("currency", "US"), ("currency", "USDX"), ("currency", "U1D"), ("currency", ""),
    ("payer_country", "USA"), ("payer_country", "U"), ("payer_country", "1A"),
    ("payer_country", ""),
    ("hour", 24), ("hour", -1),
])
def test_invalid_input_is_rejected_and_nothing_is_stored(client, field, value):
    res = pay(client, **{field: value}) if field != "amount" else pay(client, value)
    assert res.status_code == 422
    assert client.get("/assessments").json() == []


def test_missing_amount_is_rejected(client):
    assert client.post("/assess", json={"currency": "USD"}).status_code == 422


def test_non_finite_amount_is_rejected(client):
    res = client.post("/assess", content='{"amount": Infinity}',
                      headers={"content-type": "application/json"})
    assert res.status_code == 422


def test_startup_creates_the_table_on_an_empty_database(isolated_env):
    with sqlite3.connect(isolated_env) as c:
        c.execute("DROP TABLE assessments")
    with TestClient(app) as started:  # entering the context runs the lifespan
        assert started.get("/assessments").json() == []


def test_init_keeps_existing_rows_and_legacy_columns(isolated_env):
    legacy = sqlite3.connect(isolated_env)
    legacy.execute("DROP TABLE assessments")
    legacy.execute("""CREATE TABLE assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        capture_id TEXT, order_id TEXT, amount REAL, currency TEXT,
        payer_country TEXT, risk_score REAL, decision TEXT,
        model_rank REAL, model_raw_score REAL, rule_points INTEGER,
        reasons TEXT, model_version TEXT, created_at TEXT, authorization_id TEXT,
        action TEXT, action_status TEXT, acted_at TEXT)""")
    legacy.execute("""CREATE TABLE events (id TEXT PRIMARY KEY, event_type TEXT)""")
    legacy.execute("INSERT INTO events VALUES ('evt-1', 'PAYMENT.CAPTURE.COMPLETED')")
    legacy.execute(
        "INSERT INTO assessments (capture_id, amount, decision, reasons, authorization_id, "
        "action, action_status) VALUES ('old-cap', 12.5, 'approve', '[]', 'AUTH-1', "
        "'capture', 'captured')")
    legacy.commit()
    legacy.close()

    assess.init()
    assess.init()  # running it twice is harmless

    with sqlite3.connect(isolated_env) as c:
        c.row_factory = sqlite3.Row
        row = c.execute("SELECT * FROM assessments").fetchall()
        assert len(row) == 1
        assert (row[0]["capture_id"], row[0]["authorization_id"], row[0]["action"],
                row[0]["action_status"]) == ("old-cap", "AUTH-1", "capture", "captured")
        assert c.execute("SELECT count(*) FROM events").fetchone()[0] == 1  # untouched
