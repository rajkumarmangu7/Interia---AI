"""Tests for Prometheus monitoring endpoint and metric helpers."""

from fastapi.testclient import TestClient

from app.config.settings import get_settings
from app.utils.metrics import (
    estimate_llm_cost_usd,
    record_llm_usage,
    record_retrieval_metrics,
)


def test_metrics_endpoint_exposes_core_metrics(client: TestClient) -> None:
    # Trigger a normal request and an unmatched 404 request first.
    res_ok = client.get("/")
    assert res_ok.status_code == 200
    res_404 = client.get("/api/does-not-exist-for-metrics-test")
    assert res_404.status_code == 404

    record_llm_usage(
        provider="groq",
        model="openai/gpt-oss-120b",
        operation="recommendations",
        status="success",
        duration_seconds=1.25,
        prompt_tokens=400,
        completion_tokens=200,
    )
    record_retrieval_metrics(
        duration_seconds=0.12,
        status="hit",
        result_count=3,
        top_score=0.87,
        total_indexed=12,
    )

    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    body = metrics_res.text

    expected_series = [
        "interia_http_requests_total",
        "interia_http_request_duration_seconds",
        "interia_llm_tokens_total",
        "interia_llm_cost_usd_total",
        "interia_retrieval_duration_seconds",
        "interia_retrieval_top_score",
        "interia_retrieval_indexed_items",
    ]
    for metric_name in expected_series:
        assert metric_name in body, f"Missing metric: {metric_name}"

    assert 'status="200"' in body
    assert 'status="404"' in body
    assert 'path="/unmatched"' in body
    assert 'token_type="prompt"' in body
    assert 'token_type="completion"' in body


def test_metrics_endpoint_enforces_bearer_token_when_configured(monkeypatch, client: TestClient) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "metrics_auth_token", "super-secret-token")

    res_unauth = client.get("/metrics")
    assert res_unauth.status_code == 401

    res_wrong = client.get("/metrics", headers={"Authorization": "Bearer wrong"})
    assert res_wrong.status_code == 401

    res_ok = client.get("/metrics", headers={"Authorization": "Bearer super-secret-token"})
    assert res_ok.status_code == 200


def test_estimate_llm_cost_usd() -> None:
    cost = estimate_llm_cost_usd("openai/gpt-oss-120b", prompt_tokens=1000, completion_tokens=500)
    # (1000 * 0.15 + 500 * 0.60) / 1_000_000 = 0.00045
    assert round(cost, 6) == 0.00045
    assert estimate_llm_cost_usd("unknown-model", 1000, 1000) == 0.0


def test_presence_tracking_and_prometheus_gauge(client: TestClient) -> None:
    from app.routes.presence import reset_presence_state_for_tests

    reset_presence_state_for_tests()

    r1 = client.post("/api/presence/ping", json={"client_id": "client-alpha-123"})
    assert r1.status_code == 200
    assert r1.json()["active_users"] == 1

    r2 = client.post("/api/presence/ping", json={"client_id": "client-bravo-456"})
    assert r2.status_code == 200
    assert r2.json()["active_users"] == 2

    # Same client refreshing updates TTL without double-counting.
    r3 = client.post("/api/presence/ping", json={"client_id": "client-alpha-123"})
    assert r3.status_code == 200
    assert r3.json()["active_users"] == 2

    rc = client.get("/api/presence/count")
    assert rc.status_code == 200
    assert rc.json()["active_users"] == 2

    metrics_text = client.get("/metrics").text
    assert "interia_active_users 2.0" in metrics_text

    rl = client.post("/api/presence/leave", json={"client_id": "client-alpha-123"})
    assert rl.status_code == 204
    assert client.get("/api/presence/count").json()["active_users"] == 1
    assert "interia_active_users 1.0" in client.get("/metrics").text

    reset_presence_state_for_tests()
