from __future__ import annotations

import httpx
import pytest
import respx

from smarthome.mackerel.client import API_BASE_URL, MackerelAPIError, MackerelClient


@respx.mock
def test_post_service_metrics_sends_payload_and_api_key() -> None:
    metrics = [
        {"name": "switchbot.hub3.living.temperature", "time": 1, "value": 22.5},
        {"name": "switchbot.hub3.living.humidity", "time": 1, "value": 50},
    ]
    route = respx.post(f"{API_BASE_URL}/api/v0/services/smarthome/tsdb").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    with MackerelClient(api_key="mk", sleep=lambda _: None) as client:
        client.post_service_metrics("smarthome", metrics)

    request = route.calls.last.request
    assert request.headers["X-Api-Key"] == "mk"
    assert request.read() == httpx.Request(
        "POST", "/", json=metrics
    ).read()


@respx.mock
def test_post_service_metrics_does_not_call_when_empty() -> None:
    route = respx.post(f"{API_BASE_URL}/api/v0/services/smarthome/tsdb")

    with MackerelClient(api_key="mk", sleep=lambda _: None) as client:
        client.post_service_metrics("smarthome", [])

    assert route.call_count == 0


@respx.mock
def test_post_retries_on_5xx_then_succeeds() -> None:
    route = respx.post(f"{API_BASE_URL}/api/v0/services/smarthome/tsdb").mock(
        side_effect=[
            httpx.Response(503, text="busy"),
            httpx.Response(503, text="busy"),
            httpx.Response(200, json={"success": True}),
        ]
    )

    with MackerelClient(api_key="mk", max_retries=3, backoff_seconds=0.0, sleep=lambda _: None) as client:
        client.post_service_metrics("smarthome", [{"name": "a", "time": 1, "value": 1}])

    assert route.call_count == 3


@respx.mock
def test_post_retries_exhausted_raises_with_last_status() -> None:
    respx.post(f"{API_BASE_URL}/api/v0/services/smarthome/tsdb").mock(
        return_value=httpx.Response(502, text="bad gateway")
    )

    with MackerelClient(api_key="mk", max_retries=2, backoff_seconds=0.0, sleep=lambda _: None) as client, pytest.raises(MackerelAPIError) as info:
        client.post_service_metrics("smarthome", [{"name": "a", "time": 1, "value": 1}])
    assert info.value.status_code == 502


@respx.mock
def test_post_4xx_does_not_retry() -> None:
    route = respx.post(f"{API_BASE_URL}/api/v0/services/smarthome/tsdb").mock(
        return_value=httpx.Response(401, text="unauthorized")
    )

    with MackerelClient(api_key="mk", max_retries=3, backoff_seconds=0.0, sleep=lambda _: None) as client, pytest.raises(MackerelAPIError) as info:
        client.post_service_metrics("smarthome", [{"name": "a", "time": 1, "value": 1}])
    assert route.call_count == 1
    assert info.value.status_code == 401
