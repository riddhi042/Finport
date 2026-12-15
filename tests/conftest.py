import os
import sys
import tempfile
from pathlib import Path

# Point the service at a throwaway database BEFORE any src module is imported, so nothing
# in these tests (including import-time code and load_dotenv) can reach data/crossborder.db.
_SESSION_DIR = tempfile.mkdtemp(prefix="crossborder-tests-")
os.environ["DATABASE_PATH"] = str(Path(_SESSION_DIR) / "session.db")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from src import assess, db, risk  # noqa: E402
from src.main import app  # noqa: E402
from tests.helpers import pay  # noqa: E402

REAL_DB = (Path(__file__).resolve().parent.parent / "data" / "crossborder.db").resolve()


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Fresh temporary database and pinned scoring settings for every test."""
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    assert Path(db.db_path()).resolve() != REAL_DB

    # risk.py reads these from the environment/.env at import time; pin them so results
    # do not depend on whoever runs the tests.
    monkeypatch.setattr(risk, "MERCHANT_COUNTRY", "US")
    monkeypatch.setattr(risk, "MERCHANT_CURRENCY", "USD")
    monkeypatch.setattr(risk, "MODEL_MIN_AMOUNT", 17000.0)
    monkeypatch.setattr(risk, "REVIEW_AT", 90.0)
    monkeypatch.setattr(risk, "HOLD_AT", 98.0)
    monkeypatch.setattr(risk, "RULE_REVIEW_AT", 40.0)
    monkeypatch.setattr(risk, "RULE_HOLD_AT", 80.0)

    assess.init()
    yield db_file


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def history(client):
    """Three stored 100.00 payments: enough history for the median rule (median = 100)."""
    for i in range(3):
        assert pay(client, 100, capture_id=f"hist-{i}").json()["decision"] == "approve"


@pytest.fixture
def make_review(client, history):
    """Create a payment the service sends to review (6x the median)."""
    def _make(capture_id):
        body = pay(client, 600, capture_id=capture_id).json()
        assert body["decision"] == "review"
        return body["id"]
    return _make
