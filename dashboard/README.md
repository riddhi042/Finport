# FinPort Streamlit dashboard

The dashboard is a separate frontend for the FastAPI risk-scoring service.

## Run

1. Start the FastAPI service from the project root:

   ```bash
   uvicorn src.main:app --reload
   ```

2. Install Streamlit if it is not already installed:

   ```bash
   pip install streamlit
   ```

3. In a second terminal, from the project root:

   ```bash
   streamlit run dashboard/app.py
   ```

The dashboard expects the API at `http://127.0.0.1:8000`. Set `API_BASE_URL` in the environment if the service is hosted elsewhere.

The dashboard uses the existing endpoints:
- `GET /health`
- `POST /assess`
- `GET /assessments`
- `GET /queue`
- `POST /queue/{assessment_id}/approve`
- `POST /queue/{assessment_id}/reject`

It does not implement risk scoring itself.
