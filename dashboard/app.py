import json
import os
from datetime import datetime

import pandas as pd
import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT = 8

st.set_page_config(
    page_title="FinPort",
    page_icon=None,
    layout="wide",
    initial_sidebar_state="collapsed",
)

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');
:root { color-scheme: dark; }
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.stApp {
  background: radial-gradient(ellipse at 50% -35%, #24262c 0%, #111216 46%, #0b0c10 100%);
  color: #f2f2f3;
}
header[data-testid="stHeader"] { background: transparent; }
.block-container { max-width: 1440px; padding: 2.2rem 3rem 3rem; }
h1, h2, h3 { font-family: 'Space Grotesk', sans-serif !important; letter-spacing: -0.035em; }
h1 { font-size: 2.1rem !important; font-weight: 600 !important; }
h2 { font-size: 1.35rem !important; font-weight: 600 !important; }
h3 { font-size: 1rem !important; font-weight: 600 !important; }
p, label, span, div { }
.small-muted { color: #858891; font-size: .82rem; }
.brand-mark {
  display:inline-flex; align-items:center; justify-content:center;
  width:34px; height:34px; border-radius:10px; background:#e8e8e8;
  color:#17181b; font:700 14px 'Space Grotesk'; margin-right:10px;
}
.topline { display:flex; align-items:center; justify-content:space-between; margin-bottom:1.5rem; }
.topline-title { display:flex; align-items:center; font:600 1.12rem 'Space Grotesk'; color:#f4f4f5; }
.connection { color:#a8d8b2; font-size:.78rem; border:1px solid #294332; background:#14251b; padding:6px 10px; border-radius:20px; }
div[data-testid="stHorizontalBlock"] { gap: 1rem; }
div[data-testid="stMetric"] {
  background: linear-gradient(145deg, #202126, #191a1f);
  border: 1px solid #303137; border-radius: 14px; padding: 16px 18px;
}
div[data-testid="stMetricLabel"] { color:#9a9ca4; font-size:.78rem; }
div[data-testid="stMetricValue"] { color:#f5f5f6; font-family:'Space Grotesk'; font-size:1.8rem; }
.panel {
  background: linear-gradient(145deg, #202126, #191a1f);
  border: 1px solid #303137; border-radius: 16px; padding: 20px 22px;
}
.panel-subtitle { color:#8f929b; font-size:.82rem; margin-top:-8px; }
.pill {
  display:inline-block; border:1px solid #393b43; background:#25262d;
  border-radius:999px; padding:5px 10px; color:#c7c8ce; font-size:.72rem;
}
div[role="radiogroup"] { gap: 8px; }
div[role="radiogroup"] label {
  background:#202126; border:1px solid #33353c; border-radius:999px;
  padding:7px 15px; color:#b8bac2;
}
div[role="radiogroup"] label:has(input:checked) {
  background:#e8e8e8; color:#17181b; border-color:#e8e8e8;
}
div[role="radiogroup"] label p { font-size:.82rem; font-weight:600; }
.stButton > button, .stFormSubmitButton > button {
  border-radius:9px; border:1px solid #e5e5e7; background:#e5e5e7;
  color:#17181b; font-weight:600; min-height:40px;
}
.stButton > button:hover, .stFormSubmitButton > button:hover {
  background:#fff; border-color:#fff; color:#111;
}
button[kind="secondary"] {
  background:#24252b !important; border:1px solid #3a3b43 !important; color:#ededee !important;
}
input, textarea, div[data-baseweb="select"] > div {
  background:#17181d !important; border-color:#363840 !important; color:#f2f2f3 !important;
}
[data-testid="stDataFrame"] { border:1px solid #303137; border-radius:12px; overflow:hidden; }
hr { border-color:#303137; }
div[data-testid="stAlert"] { border-radius:10px; }
footer { visibility:hidden; }
#MainMenu { visibility:hidden; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


def api_get(path):
    return requests.get(f"{API_BASE}{path}", timeout=TIMEOUT)


def api_post(path, payload=None):
    return requests.post(f"{API_BASE}{path}", json=payload, timeout=TIMEOUT)


def get_json(path, fallback=None):
    try:
        response = api_get(path)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        return fallback


def status_label(value):
    return str(value or "unknown").replace("_", " ").title()


def reason_text(value):
    if isinstance(value, list):
        return ", ".join(str(x) for x in value)
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return ", ".join(str(x) for x in parsed)
        except (ValueError, TypeError):
            pass
    return str(value or "—")


def money(value, currency="USD"):
    try:
        return f"{currency} {float(value):,.2f}"
    except (TypeError, ValueError):
        return "—"


health = get_json("/health")
connected = bool(health and health.get("status") == "ok")

st.markdown(
    f"""
    <div class="topline">
      <div class="topline-title"><span class="brand-mark">FP</span>FinPort
        <span style="color:#777982;font-weight:400;margin-left:10px;font-size:.8rem">Risk operations</span>
      </div>
      <div class="{'connection' if connected else 'pill'}">
        {'API connected' if connected else 'API unavailable'}
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

page = st.radio(
    "Navigation",
    ["Overview", "Assess payment", "Assessments", "Review queue"],
    horizontal=True,
    label_visibility="collapsed",
)

assessments = get_json("/assessments", [])
queue = get_json("/queue", [])
if not isinstance(assessments, list):
    assessments = []
if not isinstance(queue, list):
    queue = []

df = pd.DataFrame(assessments)
if not df.empty:
    for col in ["risk_score", "amount"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

if page == "Overview":
    st.title("Overview")
    st.markdown('<div class="small-muted">A live view of payment decisions and review activity.</div>', unsafe_allow_html=True)
    st.write("")
    total = len(df)
    approved = int((df.get("decision", pd.Series(dtype=str)) == "approve").sum()) if total else 0
    review = int((df.get("action_status", pd.Series(dtype=str)) == "pending_review").sum()) if total else 0
    blocked = int((df.get("decision", pd.Series(dtype=str)) == "hold").sum()) if total else 0
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Payments assessed", f"{total:,}")
    c2.metric("Approved", f"{approved:,}")
    c3.metric("Pending review", f"{review:,}")
    c4.metric("Blocked", f"{blocked:,}")

    left, right = st.columns([1.55, 1])
    with left:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.subheader("Recent payments")
        st.markdown('<div class="panel-subtitle">Latest assessments recorded by the service</div>', unsafe_allow_html=True)
        if df.empty:
            st.info("No assessments yet. Submit a payment to start building your activity.")
        else:
            cols = [c for c in ["id", "capture_id", "amount", "currency", "payer_country", "risk_score", "decision", "action_status", "created_at"] if c in df.columns]
            recent = df[cols].head(8).copy()
            if "risk_score" in recent:
                recent["risk_score"] = recent["risk_score"].map(lambda x: f"{x:.1f}" if pd.notna(x) else "—")
            st.dataframe(recent, use_container_width=True, hide_index=True)
        st.markdown('</div>', unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.subheader("Decision mix")
        st.markdown('<div class="panel-subtitle">Distribution across stored assessments</div>', unsafe_allow_html=True)
        if total and "decision" in df:
            mix = df["decision"].value_counts().rename_axis("Decision").to_frame("Payments")
            st.bar_chart(mix, use_container_width=True, height=220)
        else:
            st.markdown('<div class="small-muted" style="padding:35px 0">Decision analytics will appear after the first assessment.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    st.write("")
    st.markdown('<div class="panel">', unsafe_allow_html=True)
    st.subheader("Review queue")
    st.markdown('<div class="panel-subtitle">Borderline payments waiting for a human decision</div>', unsafe_allow_html=True)
    if queue:
        qdf = pd.DataFrame(queue)
        show_cols = [c for c in ["id", "capture_id", "amount", "currency", "payer_country", "risk_score", "created_at"] if c in qdf.columns]
        st.dataframe(qdf[show_cols].head(5), use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="small-muted" style="padding:18px 0">The queue is clear. No payments are awaiting review.</div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

elif page == "Assess payment":
    st.title("Assess payment")
    st.markdown('<div class="small-muted">Submit payment details to the risk-scoring service.</div>', unsafe_allow_html=True)
    st.write("")
    with st.container():
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        with st.form("assess_payment"):
            a, b = st.columns(2)
            with a:
                amount = st.number_input("Payment amount", min_value=0.01, value=17000.0, step=100.0, format="%.2f")
                currency = st.text_input("Currency", value="USD", max_chars=3).upper()
                payer_country = st.text_input("Payer country (optional)", value="", max_chars=2).upper()
            with b:
                capture_id = st.text_input("Capture ID (optional)", value="")
                order_id = st.text_input("Order ID (optional)", value="")
                hour = st.number_input("Payment hour (optional)", min_value=0, max_value=23, value=12)
            submitted = st.form_submit_button("Run risk assessment", use_container_width=True)
        if submitted:
            payload = {
                "amount": amount,
                "currency": currency,
                "payer_country": payer_country or None,
                "capture_id": capture_id or None,
                "order_id": order_id or None,
                "hour": int(hour),
            }
            try:
                response = api_post("/assess", payload)
                if response.ok:
                    result = response.json()
                    st.session_state["last_assessment"] = result
                    st.success("Assessment completed.")
                else:
                    st.error(f"Assessment failed ({response.status_code}): {response.text}")
            except requests.RequestException as exc:
                st.error(f"Could not reach the API: {exc}")
        st.markdown('</div>', unsafe_allow_html=True)

    result = st.session_state.get("last_assessment")
    if result:
        st.write("")
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.subheader("Assessment result")
        r1, r2, r3 = st.columns(3)
        r1.metric("Risk score", f"{float(result.get('risk_score', 0)):.1f}")
        r2.metric("Decision", status_label(result.get("decision")))
        r3.metric("Action status", status_label(result.get("action_status")))
        st.markdown("**Decision reasons**")
        reasons = result.get("reasons") or []
        if reasons:
            for reason in reasons:
                st.markdown(f"- {reason}")
        else:
            st.markdown('<div class="small-muted">No additional reasons returned.</div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

elif page == "Assessments":
    st.title("Assessments")
    st.markdown('<div class="small-muted">Search and inspect the latest stored payment assessments.</div>', unsafe_allow_html=True)
    if df.empty:
        st.info("No assessments have been recorded yet.")
    else:
        search = st.text_input("Filter by capture ID, country, currency or decision", placeholder="Type to filter…")
        filtered = df.copy()
        if search:
            mask = pd.Series(False, index=filtered.index)
            for col in ["capture_id", "payer_country", "currency", "decision", "action_status"]:
                if col in filtered:
                    mask |= filtered[col].astype(str).str.contains(search, case=False, na=False)
            filtered = filtered[mask]
        display_cols = [c for c in ["id", "capture_id", "amount", "currency", "payer_country", "risk_score", "decision", "action_status", "created_at"] if c in filtered.columns]
        st.dataframe(filtered[display_cols], use_container_width=True, hide_index=True)
        st.caption(f"{len(filtered)} matching assessments")

elif page == "Review queue":
    st.title("Review queue")
    st.markdown('<div class="small-muted">Human decisions for payments flagged for review.</div>', unsafe_allow_html=True)
    if not queue:
        st.success("No payments are waiting for review.")
    else:
        for item in queue:
            assessment_id = item.get("id")
            with st.container():
                st.markdown('<div class="panel">', unsafe_allow_html=True)
                left, right = st.columns([3, 1])
                with left:
                    st.markdown(f"**Assessment #{assessment_id}**")
                    st.markdown(
                        f'<span class="small-muted">{item.get("capture_id") or "No capture ID"} · '
                        f'{item.get("payer_country") or "Country unavailable"} · '
                        f'{item.get("created_at") or "Time unavailable"}</span>',
                        unsafe_allow_html=True,
                    )
                    x1, x2, x3 = st.columns(3)
                    x1.metric("Amount", money(item.get("amount"), item.get("currency", "USD")))
                    x2.metric("Risk score", f"{float(item.get('risk_score') or 0):.1f}")
                    x3.metric("Rule points", item.get("rule_points", "—"))
                    st.markdown(f"**Reasons:** {reason_text(item.get('reasons'))}")
                with right:
                    st.write("")
                    if st.button("Approve", key=f"approve_{assessment_id}", use_container_width=True):
                        try:
                            res = api_post(f"/queue/{assessment_id}/approve")
                            if res.ok:
                                st.success("Payment approved.")
                                st.rerun()
                            elif res.status_code == 409:
                                st.warning("This assessment has already been actioned.")
                                st.rerun()
                            else:
                                st.error(f"Request failed: {res.status_code}")
                        except requests.RequestException:
                            st.error("Could not reach the API.")
                    if st.button("Reject", key=f"reject_{assessment_id}", use_container_width=True):
                        try:
                            res = api_post(f"/queue/{assessment_id}/reject")
                            if res.ok:
                                st.success("Payment rejected.")
                                st.rerun()
                            elif res.status_code == 409:
                                st.warning("This assessment has already been actioned.")
                                st.rerun()
                            else:
                                st.error(f"Request failed: {res.status_code}")
                        except requests.RequestException:
                            st.error("Could not reach the API.")
                st.markdown('</div>', unsafe_allow_html=True)
                st.write("")

st.markdown(
    f'<div style="text-align:center;color:#656872;font-size:.72rem;padding-top:28px">'
    f'FinPort · Risk operations · API {API_BASE}</div>',
    unsafe_allow_html=True,
)
