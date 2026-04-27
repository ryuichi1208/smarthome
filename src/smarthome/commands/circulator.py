from __future__ import annotations

from smarthome.config import Settings
from smarthome.switchbot.client import SwitchBotClient


def execute_circulator_command(
    settings: Settings,
    *,
    command: str,
    device_id: str | None = None,
    switchbot: SwitchBotClient | None = None,
) -> dict:
    target_id = device_id or settings.circulator_device_id
    if not target_id:
        msg = (
            "circulator device id is not set: pass --device-id or set "
            "SWITCHBOT_CIRCULATOR_DEVICE_ID in the environment"
        )
        raise ValueError(msg)

    owns_client = switchbot is None
    sb = switchbot or SwitchBotClient(
        token=settings.switchbot_token.get_secret_value(),
        secret=settings.switchbot_secret.get_secret_value(),
        timeout=settings.http_timeout,
    )
    try:
        return sb.send_command(target_id, command=command)
    finally:
        if owns_client:
            sb.close()
