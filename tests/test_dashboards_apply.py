from __future__ import annotations

import httpx
import respx
from pydantic import SecretStr

from smarthome.commands.dashboards_apply import execute_dashboards_apply
from smarthome.config import Settings
from smarthome.mackerel.client import API_BASE_URL as MK_BASE
from smarthome.mackerel.client import MackerelClient
from smarthome.switchbot.client import API_BASE_URL as SB_BASE
from smarthome.switchbot.client import SwitchBotClient


def _settings(device_ids: str = "DEV1") -> Settings:
    return Settings.model_construct(
        switchbot_token=SecretStr("tok"),
        switchbot_secret=SecretStr("sec"),
        switchbot_hub3_device_ids_raw=device_ids,
        mackerel_api_key=SecretStr("mk"),
        mackerel_service_name="smarthome",
        log_level="INFO",
        http_timeout=5.0,
        run_interval=60.0,
    )


def _devices_response() -> dict:
    return {
        "statusCode": 100,
        "message": "ok",
        "body": {
            "deviceList": [
                {"deviceId": "DEV1", "deviceName": "Living", "deviceType": "Hub 3"},
                {"deviceId": "FAN1", "deviceName": "Fan", "deviceType": "Plug Mini (JP)"},
            ],
            "infraredRemoteList": [],
        },
    }


@respx.mock
def test_apply_creates_when_no_existing_dashboard() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )
    respx.get(f"{MK_BASE}/api/v0/dashboards").mock(
        return_value=httpx.Response(200, json={"dashboards": []})
    )
    create_route = respx.post(f"{MK_BASE}/api/v0/dashboards").mock(
        return_value=httpx.Response(200, json={"id": "DASH1", "urlPath": "smarthome-hub3"})
    )

    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk:
        outcome = execute_dashboards_apply(_settings(), switchbot=sb, mackerel=mk)

    assert outcome.action == "created"
    assert outcome.dashboard_id == "DASH1"
    assert outcome.url_path == "smarthome-hub3"
    assert outcome.widget_count == 4  # 1 device: 1 markdown + 3 graphs
    assert create_route.call_count == 1

    sent = create_route.calls.last.request.read()
    assert b"smarthome-hub3" in sent
    assert b"service(smarthome, switchbot.hub3.living.temperature)" in sent


@respx.mock
def test_apply_updates_when_dashboard_with_url_path_exists() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )
    respx.get(f"{MK_BASE}/api/v0/dashboards").mock(
        return_value=httpx.Response(
            200,
            json={
                "dashboards": [
                    {"id": "OTHER", "urlPath": "another", "title": "x"},
                    {"id": "DASHX", "urlPath": "smarthome-hub3", "title": "old"},
                ]
            },
        )
    )
    update_route = respx.put(f"{MK_BASE}/api/v0/dashboards/DASHX").mock(
        return_value=httpx.Response(200, json={"id": "DASHX", "urlPath": "smarthome-hub3"})
    )
    create_route = respx.post(f"{MK_BASE}/api/v0/dashboards")

    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk:
        outcome = execute_dashboards_apply(_settings(), switchbot=sb, mackerel=mk)

    assert outcome.action == "updated"
    assert outcome.dashboard_id == "DASHX"
    assert update_route.call_count == 1
    assert create_route.call_count == 0


@respx.mock
def test_apply_skips_devices_not_hub3() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )
    respx.get(f"{MK_BASE}/api/v0/dashboards").mock(
        return_value=httpx.Response(200, json={"dashboards": []})
    )
    create_route = respx.post(f"{MK_BASE}/api/v0/dashboards").mock(
        return_value=httpx.Response(200, json={"id": "D", "urlPath": "smarthome-hub3"})
    )

    with SwitchBotClient(token="tok", secret="sec") as sb, MackerelClient(api_key="mk", sleep=lambda _: None) as mk:
        outcome = execute_dashboards_apply(
            _settings(device_ids="DEV1,FAN1"), switchbot=sb, mackerel=mk
        )

    sent = create_route.calls.last.request.read()
    # Only Hub3 device gets a section; Plug Mini is dropped.
    assert b"DEV1" in sent
    assert b"FAN1" not in sent
    assert outcome.widget_count == 4  # only 1 hub3 device
