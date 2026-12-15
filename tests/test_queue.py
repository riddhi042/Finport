import pytest

from tests.helpers import pay


def by_id(client, assessment_id):
    return next(r for r in client.get("/assessments").json() if r["id"] == assessment_id)


def test_full_queue_flow(client, make_review):
    first = make_review("cap-1")
    second = make_review("cap-2")

    # Only pending_review rows are queued, newest first.
    queue = client.get("/queue").json()
    assert [r["id"] for r in queue] == [second, first]
    assert {r["action_status"] for r in queue} == {"pending_review"}
    assert all(r["acted_at"] is None for r in queue)

    # Approve the older one.
    res = client.post(f"/queue/{first}/approve")
    assert res.status_code == 200
    body = res.json()
    assert body["action_status"] == "approved"
    assert body["assessment"]["id"] == first
    assert body["assessment"]["action_status"] == "approved"
    assert body["assessment"]["acted_at"]
    assert [r["id"] for r in client.get("/queue").json()] == [second]

    # Reject the other.
    res = client.post(f"/queue/{second}/reject")
    assert res.status_code == 200
    assert res.json()["assessment"]["action_status"] == "rejected"
    assert res.json()["assessment"]["acted_at"]
    assert client.get("/queue").json() == []

    # The decisions are persisted and visible in /assessments.
    assert by_id(client, first)["action_status"] == "approved"
    assert by_id(client, second)["action_status"] == "rejected"


@pytest.mark.parametrize("verb", ["approve", "reject"])
def test_unknown_id_returns_404(client, verb):
    assert client.post(f"/queue/9999/{verb}").status_code == 404


@pytest.mark.parametrize("first,second", [
    ("approve", "approve"), ("approve", "reject"),
    ("reject", "approve"), ("reject", "reject"),
])
def test_acting_twice_returns_409_and_keeps_the_first_decision(client, make_review, first, second):
    assessment_id = make_review("cap-1")
    assert client.post(f"/queue/{assessment_id}/{first}").status_code == 200
    stored = by_id(client, assessment_id)

    assert client.post(f"/queue/{assessment_id}/{second}").status_code == 409
    assert by_id(client, assessment_id) == stored  # status and acted_at unchanged


@pytest.mark.parametrize("amount,status", [(100, "auto_approved"), (1200, "blocked")])
@pytest.mark.parametrize("verb", ["approve", "reject"])
def test_rows_that_are_not_pending_review_return_409(client, history, amount, status, verb):
    body = pay(client, amount, capture_id="cap-x").json()
    assert body["action_status"] == status
    assert client.post(f"/queue/{body['id']}/{verb}").status_code == 409
    assert by_id(client, body["id"])["action_status"] == status


def test_non_integer_id_is_rejected(client):
    assert client.post("/queue/abc/approve").status_code == 422


def test_old_void_route_is_gone(client, make_review):
    assessment_id = make_review("cap-1")
    assert client.post(f"/queue/{assessment_id}/void").status_code in (404, 405)
    assert [r["id"] for r in client.get("/queue").json()] == [assessment_id]
