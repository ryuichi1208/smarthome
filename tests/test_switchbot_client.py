from __future__ import annotations

import base64
import hashlib
import hmac

import httpx
import pytest
import respx

from smarthome.switchbot.client import (
    API_BASE_URL,
    SwitchBotAPIError,
    SwitchBotClient,
)


def _verify_signature(token: str, secret: str, headers: httpx.Headers) -> bool:
    t = headers["t"]
    nonce = headers["nonce"]
    sign = headers["sign"]
    expected = base64.b64encode(
        hmac.new(secret.encode(), f"{token}{t}{nonce}".encode(), hashlib.sha256).digest()
    ).decode()
    return sign == expected and headers["Authorization"] == token


@respx.mock
def test_list_devices_parses_payload_and_signs_request() -> None:
    route = respx.get(f"{API_BASE_URL}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "success",
                "body": {
                    "deviceList": [
                        {
                            "deviceId": "AABBCC112233",
                            "deviceName": "Living Room",
                            "deviceType": "Hub 3",
                        },
                        {
                            "deviceId": "ZZ",
                            "deviceName": "Mini",
                            "deviceType": "Plug Mini (US)",
                        },
                    ],
                    "infraredRemoteList": [],
                },
            },
        )
    )

    with SwitchBotClient(token="tok", secret="sec") as client:
        devices = client.list_devices()

    assert [d.device_id for d in devices] == ["AABBCC112233", "ZZ"]
    assert devices[0].device_type == "Hub 3"
    assert _verify_signature("tok", "sec", route.calls.last.request.headers)


@respx.mock
def test_get_hub3_status_returns_hub3_status() -> None:
    respx.get(f"{API_BASE_URL}/v1.1/devices/AABBCC112233/status").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "success",
                "body": {
                    "deviceId": "AABBCC112233",
                    "deviceType": "Hub 3",
                    "temperature": 22.5,
                    "humidity": 50,
                    "lightLevel": 12,
                    "version": "V1.0",
                },
            },
        )
    )

    with SwitchBotClient(token="tok", secret="sec") as client:
        status = client.get_hub3_status("AABBCC112233", "Living Room")

    assert status.temperature == 22.5
    assert status.humidity == 50
    assert status.light_level == 12
    assert status.device_name == "Living Room"


@respx.mock
def test_api_error_status_code_raises() -> None:
    respx.get(f"{API_BASE_URL}/v1.1/devices").mock(
        return_value=httpx.Response(
            200,
            json={"statusCode": 161, "message": "device not found", "body": {}},
        )
    )

    with SwitchBotClient(token="tok", secret="sec") as client, pytest.raises(SwitchBotAPIError) as info:
        client.list_devices()
    assert info.value.api_status == 161


@respx.mock
def test_http_error_status_raises() -> None:
    respx.get(f"{API_BASE_URL}/v1.1/devices").mock(
        return_value=httpx.Response(401, text="unauthorized")
    )

    with SwitchBotClient(token="tok", secret="sec") as client, pytest.raises(SwitchBotAPIError) as info:
        client.list_devices()
    assert info.value.status_code == 401


@respx.mock
def test_unexpected_payload_shape_raises() -> None:
    respx.get(f"{API_BASE_URL}/v1.1/devices/X/status").mock(
        return_value=httpx.Response(
            200,
            json={
                "statusCode": 100,
                "message": "success",
                "body": {"temperature": 22.5},  # missing humidity / lightLevel
            },
        )
    )

    with SwitchBotClient(token="tok", secret="sec") as client, pytest.raises(SwitchBotAPIError):
        client.get_hub3_status("X", "X")
