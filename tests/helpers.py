def pay(client, amount=50, **kwargs):
    """POST /assess with deterministic defaults (domestic, USD, fixed hour)."""
    body = {"amount": amount, "currency": "USD", "payer_country": "US", "hour": 14}
    body.update(kwargs)
    return client.post("/assess", json=body)
