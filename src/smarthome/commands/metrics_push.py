from __future__ import annotations

import time
from dataclasses import dataclass

from smarthome.config import Settings
from smarthome.logging import get_logger
from smarthome.mackerel.client import MackerelAPIError, MackerelClient
from smarthome.metrics.naming import build_metric_entries
from smarthome.switchbot.client import HUB3_DEVICE_TYPE, SwitchBotAPIError, SwitchBotClient
from smarthome.switchbot.models import DeviceInfo, Hub3Status

log = get_logger(__name__)


@dataclass
class PushOutcome:
    metrics_sent: int
    devices_succeeded: int
    devices_failed: int


class MetricsPushError(RuntimeError):
    """Fatal error during a push cycle that should propagate to the caller."""


def _resolve_target_devices(
    devices: list[DeviceInfo],
    requested_ids: list[str],
) -> list[DeviceInfo]:
    by_id = {d.device_id: d for d in devices}
    resolved: list[DeviceInfo] = []
    missing: list[str] = []
    wrong_type: list[str] = []
    for device_id in requested_ids:
        info = by_id.get(device_id)
        if info is None:
            missing.append(device_id)
            continue
        if info.device_type != HUB3_DEVICE_TYPE:
            wrong_type.append(f"{device_id}({info.device_type})")
            continue
        resolved.append(info)

    if missing or wrong_type:
        raise MetricsPushError(
            f"device id validation failed: missing={missing} wrong_type={wrong_type}"
        )
    return resolved


def execute_push(
    settings: Settings,
    *,
    switchbot: SwitchBotClient | None = None,
    mackerel: MackerelClient | None = None,
) -> PushOutcome:
    owns_switchbot = switchbot is None
    owns_mackerel = mackerel is None

    sb = switchbot or SwitchBotClient(
        token=settings.switchbot_token.get_secret_value(),
        secret=settings.switchbot_secret.get_secret_value(),
        timeout=settings.http_timeout,
    )
    mk = mackerel or MackerelClient(
        api_key=settings.mackerel_api_key.get_secret_value(),
        timeout=settings.http_timeout,
    )

    try:
        try:
            devices = sb.list_devices()
        except SwitchBotAPIError:
            log.error("switchbot.list_devices failed")
            raise

        try:
            targets = _resolve_target_devices(devices, settings.switchbot_hub3_device_ids)
        except MetricsPushError:
            log.error(
                "switchbot.device_validation_failed",
                requested=settings.switchbot_hub3_device_ids,
            )
            raise

        statuses: list[Hub3Status] = []
        failed = 0
        for info in targets:
            try:
                status = sb.get_hub3_status(info.device_id, info.device_name)
            except SwitchBotAPIError as exc:
                failed += 1
                log.warning(
                    "switchbot.status_failed",
                    device_id=info.device_id,
                    error=str(exc),
                )
                continue
            statuses.append(status)

        if not statuses:
            raise MetricsPushError("no device statuses retrieved successfully")

        timestamp = int(time.time())
        entries = build_metric_entries(statuses, timestamp)

        try:
            mk.post_service_metrics(settings.mackerel_service_name, entries)
        except MackerelAPIError:
            log.error("mackerel.post_failed", metric_count=len(entries))
            raise

        log.info(
            "metrics.push_succeeded",
            service=settings.mackerel_service_name,
            metric_count=len(entries),
            devices_succeeded=len(statuses),
            devices_failed=failed,
        )
        return PushOutcome(
            metrics_sent=len(entries),
            devices_succeeded=len(statuses),
            devices_failed=failed,
        )
    finally:
        if owns_switchbot:
            sb.close()
        if owns_mackerel:
            mk.close()
