from __future__ import annotations

import json

import httpx
import respx
from pydantic import SecretStr

from smarthome.commands.devices_list import execute_devices_list
from smarthome.config import Settings
from smarthome.switchbot.client import API_BASE_URL as SB_BASE
from smarthome.switchbot.client import SwitchBotClient


def _settings() -> Settings:
    return Settings.model_construct(
        switchbot_token=SecretStr("tok"),
        switchbot_secret=SecretStr("sec"),
        switchbot_hub3_device_ids_raw="DEV1",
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
                {"deviceId": "DEV1", "deviceName": "Living Hub", "deviceType": "Hub 3"},
                {"deviceId": "DEV2", "deviceName": "Office Hub", "deviceType": "Hub 3"},
                {"deviceId": "PLUG1", "deviceName": "Lamp", "deviceType": "Plug Mini (JP)"},
            ],
            "infraredRemoteList": [],
        },
    }


@respx.mock
def test_devices_list_table_includes_all_devices_by_default() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(_settings(), device_type=None, as_json=False, switchbot=sb)

    assert "DEVICE_ID" in output
    assert "DEV1" in output
    assert "DEV2" in output
    assert "PLUG1" in output
    assert "Plug Mini (JP)" in output


@respx.mock
def test_devices_list_filters_by_type() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(_settings(), device_type="Hub 3", as_json=False, switchbot=sb)

    assert "DEV1" in output
    assert "DEV2" in output
    assert "PLUG1" not in output


@respx.mock
def test_devices_list_filter_is_case_insensitive() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(_settings(), device_type="hub 3", as_json=False, switchbot=sb)

    assert "DEV1" in output
    assert "PLUG1" not in output


@respx.mock
def test_devices_list_json_output_is_parseable() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(_settings(), device_type="Hub 3", as_json=True, switchbot=sb)

    parsed = json.loads(output)
    assert [d["device_id"] for d in parsed] == ["DEV1", "DEV2"]
    assert parsed[0]["device_name"] == "Living Hub"
    assert parsed[0]["device_type"] == "Hub 3"


@respx.mock
def test_devices_list_no_match_returns_placeholder() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(
            _settings(), device_type="Curtain", as_json=False, switchbot=sb
        )

    assert "(no devices)" in output


@respx.mock
def test_devices_list_no_match_json_returns_empty_array() -> None:
    respx.get(f"{SB_BASE}/v1.1/devices").mock(
        return_value=httpx.Response(200, json=_devices_response())
    )

    with SwitchBotClient(token="tok", secret="sec") as sb:
        output = execute_devices_list(
            _settings(), device_type="Curtain", as_json=True, switchbot=sb
        )

    assert json.loads(output) == []
