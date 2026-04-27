from __future__ import annotations

from smarthome.dashboards.layout import build_hub3_dashboard
from smarthome.switchbot.models import DeviceInfo


def test_build_hub3_dashboard_has_section_per_device() -> None:
    devices = [
        DeviceInfo(device_id="DEV1", device_name="Living", device_type="Hub 3"),
        DeviceInfo(device_id="DEV2", device_name="Office", device_type="Hub 3"),
    ]

    dashboard = build_hub3_dashboard("smarthome", devices)

    assert dashboard["title"] == "SwitchBot Hub3"
    assert dashboard["urlPath"] == "smarthome-hub3"

    widgets = dashboard["widgets"]
    # 2 devices × (1 markdown + 3 graphs) = 8
    assert len(widgets) == 8

    types = [w["type"] for w in widgets]
    assert types == ["markdown", "graph", "graph", "graph", "markdown", "graph", "graph", "graph"]

    expressions = [w["graph"]["expression"] for w in widgets if w["type"] == "graph"]
    assert expressions == [
        "service(smarthome, switchbot.hub3.living.temperature)",
        "service(smarthome, switchbot.hub3.living.humidity)",
        "service(smarthome, switchbot.hub3.living.lightLevel)",
        "service(smarthome, switchbot.hub3.office.temperature)",
        "service(smarthome, switchbot.hub3.office.humidity)",
        "service(smarthome, switchbot.hub3.office.lightLevel)",
    ]
    assert all(w["graph"]["type"] == "expression" for w in widgets if w["type"] == "graph")


def test_build_hub3_dashboard_handles_empty_devices() -> None:
    dashboard = build_hub3_dashboard("smarthome", [])

    assert len(dashboard["widgets"]) == 1
    assert dashboard["widgets"][0]["type"] == "markdown"
    assert "No Hub 3 devices" in dashboard["widgets"][0]["markdown"]


def test_build_hub3_dashboard_disambiguates_duplicate_names() -> None:
    devices = [
        DeviceInfo(device_id="AABBCC112233", device_name="hub3", device_type="Hub 3"),
        DeviceInfo(device_id="DDEEFF445566", device_name="hub3", device_type="Hub 3"),
    ]

    dashboard = build_hub3_dashboard("smarthome", devices)

    expressions = {w["graph"]["expression"] for w in dashboard["widgets"] if w["type"] == "graph"}
    assert "service(smarthome, switchbot.hub3.hub3_2233.temperature)" in expressions
    assert "service(smarthome, switchbot.hub3.hub3_5566.temperature)" in expressions


def test_build_hub3_dashboard_overrides_name_and_url_path() -> None:
    dashboard = build_hub3_dashboard(
        "svc",
        [DeviceInfo(device_id="X", device_name="x", device_type="Hub 3")],
        name="Custom",
        url_path="custom-path",
    )

    assert dashboard["title"] == "Custom"
    assert dashboard["urlPath"] == "custom-path"
