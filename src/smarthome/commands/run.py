from __future__ import annotations

import signal
import threading
import time
from types import FrameType

from smarthome.automation.circulator import CirculatorAutomation
from smarthome.commands.metrics_push import MetricsPushError, execute_push
from smarthome.config import Settings
from smarthome.logging import get_logger
from smarthome.mackerel.client import MackerelAPIError, MackerelClient
from smarthome.switchbot.client import SwitchBotAPIError, SwitchBotClient

log = get_logger(__name__)


class _ShutdownSignal:
    def __init__(self) -> None:
        self._event = threading.Event()

    def trigger(self, signum: int, _frame: FrameType | None) -> None:
        log.info("run.shutdown_signal_received", signal=signum)
        self._event.set()

    def wait(self, seconds: float) -> bool:
        return self._event.wait(timeout=seconds)

    @property
    def is_set(self) -> bool:
        return self._event.is_set()


def execute_run(settings: Settings, interval: float) -> None:
    if interval <= 0:
        raise ValueError(f"interval must be positive, got {interval}")

    shutdown = _ShutdownSignal()
    previous_handlers = {
        signal.SIGTERM: signal.signal(signal.SIGTERM, shutdown.trigger),
        signal.SIGINT: signal.signal(signal.SIGINT, shutdown.trigger),
    }

    sb = SwitchBotClient(
        token=settings.switchbot_token.get_secret_value(),
        secret=settings.switchbot_secret.get_secret_value(),
        timeout=settings.http_timeout,
    )
    mk = MackerelClient(
        api_key=settings.mackerel_api_key.get_secret_value(),
        timeout=settings.http_timeout,
    )
    automation = (
        CirculatorAutomation(device_id=settings.circulator_device_id, switchbot=sb, mackerel=mk)
        if settings.circulator_device_id
        else None
    )

    log.info(
        "run.started",
        interval=interval,
        circulator_enabled=automation is not None,
    )
    try:
        while not shutdown.is_set:
            cycle_start = time.monotonic()
            try:
                execute_push(settings, switchbot=sb, mackerel=mk)
            except (SwitchBotAPIError, MackerelAPIError, MetricsPushError) as exc:
                log.warning(
                    "run.metrics_cycle_failed", error=str(exc), error_type=type(exc).__name__
                )

            if automation is not None:
                try:
                    automation.evaluate_once()
                except (SwitchBotAPIError, MackerelAPIError) as exc:
                    log.warning(
                        "run.automation_cycle_failed",
                        error=str(exc),
                        error_type=type(exc).__name__,
                    )

            elapsed = time.monotonic() - cycle_start
            sleep_for = max(0.0, interval - elapsed)
            if shutdown.wait(sleep_for):
                break
    finally:
        sb.close()
        mk.close()
        for sig, handler in previous_handlers.items():
            signal.signal(sig, handler)
        log.info("run.stopped")
