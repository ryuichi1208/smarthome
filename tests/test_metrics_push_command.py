from __future__ import annotations

import httpx
import pytest
import respx
from pydantic import SecretStr

from smarthome.commands.metrics_push import MetricsPushError, execute_push
from smarthome.config import Settings
from smarthome.mackerel.client import API_BASE_URL as MK_BASE
from smarthome.mackerel.client import MackerelClient
from smarthome.switchbot.client import API_BASE_URL as SB_BASE
from smarthome.switchbot.client import SwitchBotClient


def _make_settings(device_ids: list[str]) -> Settings:
    return Settings.model_construct(
        switchbot_token=SecretStr("tok"),
        switchbot_secret=SecretStr("sec"),
        switchbot_hub3_device_ids_raw=",".join(device_ids),
        mackerel_api_key=SecretStr("mk"),
        mackerel_service_name="smarthome",
        log_level="INFO",
        http_timeout=5.0,
        run_interval=60.0,
    )


@respx.mock
def test_execute_push_end_to_end() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {
                    "deviceList": [
                        {"deviceId": "DEV1", "deviceName": "Living", "deviceType": "Hub 3"}
                    ],
                    "infraredRemoteList": [],
                },
            },
        )
    )
    respx.get(f"{SB_BASE}/v1.1/devices/DEV1/status").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {
                    "deviceId": "DEV1",
                    "deviceType": "Hub 3",
                    "temperature": 22.5,
                    "humidity": 50,
                    "lightLevel": 12,
                },
            },
        )
    )
    mk_route = respx.post(f"{MK_BASE}/api/v0/services/smarthome/tsdb").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    settings = _make_settings(["DEV1"])
    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk:
        outcome = execute_push(settings, switchbot=sb, mackerel=mk)

    assert outcome.metrics_sent == 3
    assert outcome.devices_succeeded == 1
    assert outcome.devices_failed == 0
    assert mk_route.call_count == 1


@respx.mock
def test_execute_push_rejects_unknown_device_id() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {"deviceList": [], "infraredRemoteList": []},
            },
        )
    )

    settings = _make_settings(["MISSING"])
    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk, pytest.raises(MetricsPushError):
        execute_push(settings, switchbot=sb, mackerel=mk)


@respx.mock
def test_execute_push_rejects_non_hub3_device() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {
                    "deviceList": [
                        {"deviceId": "DEV1", "deviceName": "x", "deviceType": "Plug Mini (JP)"}
                    ],
                    "infraredRemoteList": [],
                },
            },
        )
    )

    settings = _make_settings(["DEV1"])
    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk, pytest.raises(MetricsPushError):
        execute_push(settings, switchbot=sb, mackerel=mk)


@respx.mock
def test_execute_push_continues_on_partial_status_failure() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {
                    "deviceList": [
                        {"deviceId": "DEV1", "deviceName": "Living", "deviceType": "Hub 3"},
                        {"deviceId": "DEV2", "deviceName": "Office", "deviceType": "Hub 3"},
                    ],
                    "infraredRemoteList": [],
                },
            },
        )
    )
    respx.get(f"{SB_BASE}/v1.1/devices/DEV1/status").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "ok",
                "body": {
                    "deviceId": "DEV1",
                    "deviceType": "Hub 3",
                    "temperature": 22.5,
                    "humidity": 50,
                    "lightLevel": 12,
                },
            },
        )
    )
    respx.get(f"{SB_BASE}/v1.1/devices/DEV2/status").mock(
        return_value=httpx.Response(500, text="boom")
    )
    mk_route = respx.post(f"{MK_BASE}/api/v0/services/smarthome/tsdb").mock(
        return_value=httpx.Response(200, json={"success": True})
    )

    settings = _make_settings(["DEV1", "DEV2"])
    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk:
        outcome = execute_push(settings, switchbot=sb, mackerel=mk)

    assert outcome.devices_succeeded == 1
    assert outcome.devices_failed == 1
    assert outcome.metrics_sent == 3
    assert mk_route.call_count == 1
