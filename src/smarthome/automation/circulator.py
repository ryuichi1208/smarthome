from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from smarthome.logging import get_logger
from smarthome.mackerel.client import MackerelClient
from smarthome.switchbot.client import SwitchBotClient

log = get_logger(__name__)

CirculatorAction = Literal["turn_on", "turn_off", "noop"]

OPEN_ALERT_STATUSES = frozenset({"CRITICAL", "WARNING"})


def is_temperature_alert(alert: dict) -> bool:
    """True if the alert's metric name suggests a temperature monitor."""
    if alert.get("status") not in OPEN_ALERT_STATUSES:
        return False
    metric = alert.get("value", {}).get("name") if isinstance(alert.get("value"), dict) else None
    metric = metric or alert.get("metric") or ""
    return ".temperature" in metric or metric.endswith("temperature")


@dataclass
class CirculatorAutomation:
    """Edge-triggered SwitchBot circulator controller driven by Mackerel alerts.

    Tracks the last desired state in memory so that we only call the SwitchBot
    command API when the desired state changes.
    """

    device_id: str
    switchbot: SwitchBotClient
    mackerel: MackerelClient
    _last_state: bool | None = None

    def evaluate_once(self) -> CirculatorAction:
        alerts = self.mackerel.list_open_alerts()
        should_be_on = any(is_temperature_alert(a) for a in alerts)
        return self._apply(should_be_on)

    def _apply(self, should_be_on: bool) -> CirculatorAction:
        if self._last_state is not None and self._last_state == should_be_on:
            return "noop"

        if should_be_on:
            self.switchbot.send_command(self.device_id, command="turnOn")
            log.info("circulator.turned_on", device_id=self.device_id)
            self._last_state = True
            return "turn_on"

        self.switchbot.send_command(self.device_id, command="turnOff")
        log.info("circulator.turned_off", device_id=self.device_id)
        self._last_state = False
        return "turn_off"

    @classmethod
    def from_alerts(
        cls,
        device_id: str,
        switchbot: SwitchBotClient,
        mackerel: MackerelClient,
        alerts: Iterable[dict],
        previous_state: bool | None = None,
    ) -> tuple[CirculatorAction, bool | None]:
        """Pure helper for tests: given pre-fetched alerts, decide and act.

        Returns (action, new_last_state).
        """
        instance = cls(device_id=device_id, switchbot=switchbot, mackerel=mackerel)
        instance._last_state = previous_state
        should_be_on = any(is_temperature_alert(a) for a in alerts)
        action = instance._apply(should_be_on)
        return action, instance._last_state
