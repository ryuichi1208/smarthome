from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest
import respx

from smarthome.automation.circulator import CirculatorAutomation, is_temperature_alert
from smarthome.mackerel.client import API_BASE_URL as MK_BASE
from smarthome.mackerel.client import MackerelClient
from smarthome.switchbot.client import API_BASE_URL as SB_BASE
from smarthome.switchbot.client import SwitchBotClient


def test_is_temperature_alert_matches_metric_with_temperature_field() -> None:
    alert = {
        "status": "CRITICAL",
        "value": {"name": "switchbot.hub3.living.temperature"},
    }
    assert is_temperature_alert(alert) is True


def test_is_temperature_alert_matches_legacy_metric_field() -> None:
    alert = {"status": "WARNING", "metric": "switchbot.hub3.living.temperature"}
    assert is_temperature_alert(alert) is True


def test_is_temperature_alert_ignores_resolved_alerts() -> None:
    alert = {"status": "OK", "value": {"name": "switchbot.hub3.living.temperature"}}
    assert is_temperature_alert(alert) is False


def test_is_temperature_alert_ignores_non_temperature_metrics() -> None:
    alert = {"status": "CRITICAL", "value": {"name": "switchbot.hub3.living.humidity"}}
    assert is_temperature_alert(alert) is False


@respx.mock
def test_evaluate_once_turns_on_when_temperature_alert_open() -> None:
    respx.get(f"{MK_BASE}/api/v0/alerts").mock(
        return_value=httpx.Response(
            200,
            json={
                "alerts": [
                    {
                        "id": "A1",
                        "status": "CRITICAL",
                        "value": {"name": "switchbot.hub3.living.temperature"},
                    }
                ]
            },
        )
    )
    cmd_route = respx.post(f"{SB_BASE}/v1.1/devices/FAN1/commands").mock(
        return_value=httpx.Response(200, json={"statusCode": 100, "message": "ok", "body": {}})
    )

    with SwitchBotClient(token="t", secret="s") as sb, MackerelClient(api_key="k", sleep=lambda _: None) as mk:
        automation = CirculatorAutomation(device_id="FAN1", switchbot=sb, mackerel=mk)
        action = automation.evaluate_once()

    assert action == "turn_on"
    body = cmd_route.calls.last.request.read()
    assert b'"command": "turnOn"' in body or b'"command":"turnOn"' in body


@respx.mock
def test_evaluate_once_turns_off_when_no_alert() -> None:
    respx.get(f"{MK_BASE}/api/v0/alerts").mock(
        return_value=httpx.Response(200, json={"alerts": []})
    )
    cmd_route = respx.post(f"{SB_BASE}/v1.1/devices/FAN1/commands").mock(
        return_value=httpx.Response(200, json={"statusCode": 100, "message": "ok", "body": {}})
    )

    with SwitchBotClient(token="t", secret="s") as sb, MackerelClient(api_key="k", sleep=lambda _: None) as mk:
        automation = CirculatorAutomation(device_id="FAN1", switchbot=sb, mackerel=mk)
        action = automation.evaluate_once()

    assert action == "turn_off"
    body = cmd_route.calls.last.request.read()
    assert b"turnOff" in body


def test_apply_is_edge_triggered_when_state_unchanged() -> None:
    sb = MagicMock()
    mk = MagicMock()
    automation = CirculatorAutomation(device_id="FAN1", switchbot=sb, mackerel=mk)

    # First call with True -> sends turnOn
    assert automation._apply(True) == "turn_on"
    sb.send_command.assert_called_once()
    sb.reset_mock()

    # Second call with True -> noop
    assert automation._apply(True) == "noop"
    sb.send_command.assert_not_called()

    # Transition True -> False sends turnOff
    assert automation._apply(False) == "turn_off"
    sb.send_command.assert_called_once()
    sb.reset_mock()

    # Same False again -> noop
    assert automation._apply(False) == "noop"
    sb.send_command.assert_not_called()


def test_from_alerts_helper_decides_action_and_returns_state() -> None:
    sb = MagicMock()
    mk = MagicMock()
    alerts = [{"status": "CRITICAL", "value": {"name": "switchbot.hub3.x.temperature"}}]

    action, state = CirculatorAutomation.from_alerts(
        device_id="FAN1",
        switchbot=sb,
        mackerel=mk,
        alerts=alerts,
        previous_state=None,
    )

    assert action == "turn_on"
    assert state is True


@respx.mock
def test_evaluate_once_only_temperature_alerts_trigger() -> None:
    respx.get(f"{MK_BASE}/api/v0/alerts").mock(
        return_value=httpx.Response(
            200,
            json={
                "alerts": [
                    {
                        "id": "A1",
                        "status": "CRITICAL",
                        "value": {"name": "switchbot.hub3.living.humidity"},
                    },
                    {
                        "id": "A2",
                        "status": "WARNING",
                        "value": {"name": "loadavg5"},
                    },
                ]
            },
        )
    )
    cmd_route = respx.post(f"{SB_BASE}/v1.1/devices/FAN1/commands").mock(
        return_value=httpx.Response(200, json={"statusCode": 100, "message": "ok", "body": {}})
    )

    with SwitchBotClient(token="t", secret="s") as sb, MackerelClient(api_key="k", sleep=lambda _: None) as mk:
        automation = CirculatorAutomation(device_id="FAN1", switchbot=sb, mackerel=mk)
        # No prior state, no temperature alert -> should send turnOff once
        action = automation.evaluate_once()

    assert action == "turn_off"
    body = cmd_route.calls.last.request.read()
    assert b"turnOff" in body


@respx.mock
def test_circulator_command_sets_correct_payload() -> None:
    route = respx.post(f"{SB_BASE}/v1.1/devices/FAN1/commands").mock(
        return_value=httpx.Response(200, json={"statusCode": 100, "message": "ok", "body": {}})
    )

    with SwitchBotClient(token="t", secret="s") as sb:
        sb.send_command("FAN1", command="turnOn")

    request = route.calls.last.request
    payload = request.read()
    assert b'"commandType": "command"' in payload or b'"commandType":"command"' in payload
    assert b'"command": "turnOn"' in payload or b'"command":"turnOn"' in payload
    assert b'"parameter": "default"' in payload or b'"parameter":"default"' in payload


@respx.mock
def test_circulator_command_raises_on_api_error() -> None:
    respx.post(f"{SB_BASE}/v1.1/devices/FAN1/commands").mock(
        return_value=httpx.Response(
            200,
            json={"statusCode": 161, "message": "device offline", "body": {}},
        )
    )

    with SwitchBotClient(token="t", secret="s") as sb:
        from smarthome.switchbot.client import SwitchBotAPIError

        with pytest.raises(SwitchBotAPIError) as info:
            sb.send_command("FAN1", command="turnOn")
        assert info.value.api_status == 161
