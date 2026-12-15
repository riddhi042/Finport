import json
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from src import db, risk

router = APIRouter()

# Decision -> action_status set at assessment time. No external calls are made.
STATUS_BY_DECISION = {
    "approve": "auto_approved",
    "hold": "blocked",
    "review": "pending_review",
}

# Columns kept from the PayPal version (authorization_id, action) are left in place and unused.
_COLUMNS = (
    ("authorization_id", "TEXT"),
    ("action", "TEXT"),
    ("action_status", "TEXT"),
    ("acted_at", "TEXT"),
)


def init():
    """Create the assessments table if needed. Never drops or rewrites existing rows."""
    with db.conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            capture_id TEXT, order_id TEXT, amount REAL, currency TEXT,
            payer_country TEXT, risk_score REAL, decision TEXT,
            model_rank REAL, model_raw_score REAL, rule_points INTEGER,
            reasons TEXT, model_version TEXT, created_at TEXT,
            authorization_id TEXT, action TEXT, action_status TEXT, acted_at TEXT)""")
        existing = {row["name"] for row in c.execute("PRAGMA table_info(assessments)")}
        for name, column_type in _COLUMNS:
            if name not in existing:
                c.execute(f"ALTER TABLE assessments ADD COLUMN {name} {column_type}")


def _now():
    return datetime.now(timezone.utc).isoformat()


def prior_amounts(exclude_capture_id=None, limit=50, c=None):
    query = ("SELECT amount FROM assessments WHERE capture_id IS NULL OR capture_id != ? "
             "ORDER BY id DESC LIMIT ?")
    params = (exclude_capture_id or "", limit)
    if c is not None:
        rows = c.execute(query, params).fetchall()
    else:
        with db.conn() as own:
            rows = own.execute(query, params).fetchall()
    return [r["amount"] for r in rows]


def _public(row):
    """A stored row in the shape /assess returns (reasons as a list)."""
    out = dict(row)
    out["reasons"] = json.loads(out["reasons"]) if out.get("reasons") else []
    return out


class AssessRequest(BaseModel):
    amount: float = Field(gt=0, allow_inf_nan=False)
    currency: str = Field(default="USD", pattern=r"^[A-Za-z]{3}$")
    payer_country: str | None = Field(default=None, pattern=r"^[A-Za-z]{2}$")
    hour: int | None = Field(default=None, ge=0, le=23)
    capture_id: str | None = Field(default=None, max_length=128)
    order_id: str | None = Field(default=None, max_length=128)
    dry_run: bool = False

    @field_validator("currency", "payer_country", mode="after")
    @classmethod
    def _upper(cls, value):
        return value.upper() if value is not None else None

    @field_validator("capture_id", "order_id", mode="after")
    @classmethod
    def _blank_to_none(cls, value):
        value = value.strip() if value is not None else None
        return value or None


def assess_and_store(amount, currency="USD", payer_country=None, hour=None,
                     capture_id=None, order_id=None):
    """Score a payment and store it. Returns (stored_row_dict, created).

    Idempotent on capture_id: if that capture was already assessed, the stored row
    is returned and nothing is inserted.
    """
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")  # serialise concurrent callers: check + insert is atomic
        if capture_id:
            existing = c.execute(
                "SELECT * FROM assessments WHERE capture_id = ? ORDER BY id LIMIT 1",
                (capture_id,),
            ).fetchone()
            if existing:
                return dict(existing), False

        r = risk.assess(amount, currency, payer_country, hour,
                        prior_amounts(capture_id, c=c))
        cursor = c.execute(
            """INSERT INTO assessments (capture_id, order_id, amount, currency,
               payer_country, risk_score, decision, model_rank, model_raw_score,
               rule_points, reasons, model_version, created_at, action_status)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (capture_id, order_id, amount, currency, payer_country, r["risk_score"],
             r["decision"], r["model_rank"], r["model_raw_score"], r["rule_points"],
             json.dumps(r["reasons"]), r["model_version"], _now(),
             STATUS_BY_DECISION[r["decision"]]),
        )
        row = c.execute(
            "SELECT * FROM assessments WHERE id = ?", (cursor.lastrowid,)
        ).fetchone()
        return dict(row), True


def pending_review():
    with db.conn() as c:
        return [dict(row) for row in c.execute(
            "SELECT * FROM assessments WHERE action_status = 'pending_review' "
            "ORDER BY id DESC"
        )]


def resolve_pending(assessment_id, new_status):
    """Move a pending_review row to approved/rejected.

    Returns the updated row, or None if the id does not exist. Raises ValueError if
    the row exists but is not pending_review.
    """
    with db.conn() as c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
        ).fetchone()
        if row is None:
            return None
        if row["action_status"] != "pending_review":
            raise ValueError(row["action_status"])
        c.execute(
            "UPDATE assessments SET action_status = ?, acted_at = ? WHERE id = ?",
            (new_status, _now(), assessment_id),
        )
        return dict(c.execute(
            "SELECT * FROM assessments WHERE id = ?", (assessment_id,)
        ).fetchone())


def queue_action(assessment_id, new_status):
    try:
        row = resolve_pending(assessment_id, new_status)
    except ValueError:
        raise HTTPException(
            status_code=409, detail="Assessment is not pending review"
        ) from None
    if row is None:
        raise HTTPException(status_code=404, detail="Assessment not found")
    return {"assessment": row, "action_status": new_status}


@router.post("/assess")
def assess_endpoint(req: AssessRequest):
    if req.dry_run:
        return risk.assess(req.amount, req.currency, req.payer_country, req.hour,
                           prior_amounts(req.capture_id))
    row, _created = assess_and_store(req.amount, req.currency, req.payer_country,
                                     req.hour, req.capture_id, req.order_id)
    return _public(row)


@router.get("/assessments")
def list_assessments():
    with db.conn() as c:
        return [dict(r) for r in c.execute(
            "SELECT * FROM assessments ORDER BY id DESC LIMIT 100")]


@router.get("/queue")
def queue():
    return pending_review()


@router.post("/queue/{assessment_id}/approve")
def approve(assessment_id: int):
    return queue_action(assessment_id, "approved")


@router.post("/queue/{assessment_id}/reject")
def reject(assessment_id: int):
    return queue_action(assessment_id, "rejected")
