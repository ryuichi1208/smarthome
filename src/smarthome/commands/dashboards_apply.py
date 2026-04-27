from __future__ import annotations

from dataclasses import dataclass

from smarthome.config import Settings
from smarthome.dashboards.layout import DEFAULT_NAME, DEFAULT_URL_PATH, build_hub3_dashboard
from smarthome.logging import get_logger
from smarthome.mackerel.client import MackerelClient
from smarthome.switchbot.client import HUB3_DEVICE_TYPE, SwitchBotClient
from smarthome.switchbot.models import DeviceInfo

log = get_logger(__name__)


@dataclass
class ApplyOutcome:
    action: str  # "created" | "updated"
    dashboard_id: str
    url_path: str
    widget_count: int


def _resolve_hub3_devices(devices: list[DeviceInfo], requested_ids: list[str]) -> list[DeviceInfo]:
    by_id = {d.device_id: d for d in devices}
    resolved: list[DeviceInfo] = []
    for device_id in requested_ids:
        info = by_id.get(device_id)
        if info is None or info.device_type != HUB3_DEVICE_TYPE:
            continue
        resolved.append(info)
    return resolved


def execute_dashboards_apply(
    settings: Settings,
    *,
    name: str = DEFAULT_NAME,
    url_path: str = DEFAULT_URL_PATH,
    switchbot: SwitchBotClient | None = None,
    mackerel: MackerelClient | None = None,
) -> ApplyOutcome:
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
        all_devices = sb.list_devices()
        targets = _resolve_hub3_devices(all_devices, settings.switchbot_hub3_device_ids)
        dashboard = build_hub3_dashboard(
            settings.mackerel_service_name,
            targets,
            name=name,
            url_path=url_path,
        )

        existing = next(
            (d for d in mk.list_dashboards() if d.get("urlPath") == url_path),
            None,
        )

        if existing is None:
            created = mk.create_dashboard(dashboard)
            outcome = ApplyOutcome(
                action="created",
                dashboard_id=created.get("id", ""),
                url_path=url_path,
                widget_count=len(dashboard["widgets"]),
            )
            log.info(
                "dashboards.created",
                dashboard_id=outcome.dashboard_id,
                url_path=url_path,
                widget_count=outcome.widget_count,
                devices=len(targets),
            )
            return outcome

        updated = mk.update_dashboard(existing["id"], dashboard)
        outcome = ApplyOutcome(
            action="updated",
            dashboard_id=updated.get("id", existing["id"]),
            url_path=url_path,
            widget_count=len(dashboard["widgets"]),
        )
        log.info(
            "dashboards.updated",
            dashboard_id=outcome.dashboard_id,
            url_path=url_path,
            widget_count=outcome.widget_count,
            devices=len(targets),
        )
        return outcome
    finally:
        if owns_switchbot:
            sb.close()
        if owns_mackerel:
            mk.close()
