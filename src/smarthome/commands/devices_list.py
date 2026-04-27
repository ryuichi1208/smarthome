from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict

from smarthome.config import Settings
from smarthome.switchbot.client import SwitchBotClient
from smarthome.switchbot.models import DeviceInfo


def _filter_by_type(devices: Iterable[DeviceInfo], device_type: str | None) -> list[DeviceInfo]:
    if device_type is None:
        return list(devices)
    target = device_type.casefold()
    return [d for d in devices if d.device_type.casefold() == target]


def _format_table(devices: list[DeviceInfo]) -> str:
    if not devices:
        return "(no devices)"

    headers = ("DEVICE_ID", "DEVICE_TYPE", "DEVICE_NAME")
    rows = [(d.device_id, d.device_type, d.device_name) for d in devices]
    widths = [max(len(headers[i]), *(len(row[i]) for row in rows)) for i in range(3)]

    lines = [
        "  ".join(headers[i].ljust(widths[i]) for i in range(3)),
        "  ".join("-" * widths[i] for i in range(3)),
    ]
    lines.extend("  ".join(row[i].ljust(widths[i]) for i in range(3)) for row in rows)
    return "\n".join(lines)


def _format_json(devices: list[DeviceInfo]) -> str:
    return json.dumps([asdict(d) for d in devices], ensure_ascii=False, indent=2)


def execute_devices_list(
    settings: Settings,
    *,
    device_type: str | None,
    as_json: bool,
    switchbot: SwitchBotClient | None = None,
) -> str:
    owns_client = switchbot is None
    sb = switchbot or SwitchBotClient(
        token=settings.switchbot_token.get_secret_value(),
        secret=settings.switchbot_secret.get_secret_value(),
        timeout=settings.http_timeout,
    )
    try:
        devices = _filter_by_type(sb.list_devices(), device_type)
    finally:
        if owns_client:
            sb.close()

    return _format_json(devices) if as_json else _format_table(devices)
