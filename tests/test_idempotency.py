from tests.helpers import pay


def count(client):
    return len(client.get("/assessments").json())


def test_same_capture_id_returns_stored_assessment_without_a_duplicate(client):
    first = pay(client, 50, capture_id="cap-1", order_id="ord-1")
    second = pay(client, 50, capture_id="cap-1", order_id="ord-1")
    assert first.status_code == second.status_code == 200
    assert second.json() == first.json()
    assert count(client) == 1


def test_repeat_returns_the_stored_row_even_if_the_request_differs(client):
    first = pay(client, 50, capture_id="cap-1").json()
    again = pay(client, 99999, currency="EUR", payer_country="DE", capture_id="cap-1").json()
    assert again["id"] == first["id"]
    assert again["amount"] == 50
    assert again["decision"] == first["decision"]
    assert count(client) == 1


def test_repeat_does_not_reset_a_decision_already_made(client, make_review):
    assessment_id = make_review("cap-r")
    assert client.post(f"/queue/{assessment_id}/approve").status_code == 200
    again = pay(client, 600, capture_id="cap-r").json()
    assert again["id"] == assessment_id
    assert again["action_status"] == "approved"


def test_different_capture_ids_are_separate_assessments(client):
    a = pay(client, 50, capture_id="cap-1").json()
    b = pay(client, 50, capture_id="cap-2").json()
    assert a["id"] != b["id"]
    assert count(client) == 2


def test_requests_without_capture_id_are_never_deduplicated(client):
    a = pay(client, 50).json()
    b = pay(client, 50).json()
    assert a["id"] != b["id"]
    assert count(client) == 2


def test_blank_capture_id_is_treated_as_missing(client):
    a = pay(client, 50, capture_id="  ").json()
    b = pay(client, 50, capture_id="").json()
    assert a["id"] != b["id"]
    assert a["capture_id"] is None


def test_dry_run_scores_without_storing_or_consuming_the_capture_id(client):
    dry = pay(client, 50, capture_id="cap-1", dry_run=True)
    assert dry.status_code == 200
    assert dry.json()["decision"] == "approve"
    assert count(client) == 0
    pay(client, 50, capture_id="cap-1")
    assert count(client) == 1
