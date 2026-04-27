from __future__ import annotations

from smarthome.metrics.naming import build_metric_entries, slugify_device_label
from smarthome.switchbot.models import Hub3Status


def test_slugify_lowercases_and_replaces_special_chars() -> None:
    assert slugify_device_label("Living Room Hub3!") == "living_room_hub3"


def test_slugify_collapses_consecutive_underscores() -> None:
    assert slugify_device_label("a   --  b") == "a_b"


def test_slugify_returns_unnamed_for_empty_after_normalization() -> None:
    assert slugify_device_label("!!!") == "unnamed"
    assert slugify_device_label("") == "unnamed"


def test_build_metric_entries_creates_three_metrics_per_device() -> None:
    statuses = [
        Hub3Status(
            device_id="DEV1",
            device_name="Living Room",
            temperature=22.5,
            humidity=50,
            light_level=12,
        )
    ]

    entries = build_metric_entries(statuses, timestamp=1714200000)

    names = [e["name"] for e in entries]
    assert names == [
        "switchbot.hub3.living_room.temperature",
        "switchbot.hub3.living_room.humidity",
        "switchbot.hub3.living_room.lightLevel",
    ]
    assert all(e["time"] == 1714200000 for e in entries)
    assert [e["value"] for e in entries] == [22.5, 50, 12]


def test_build_metric_entries_disambiguates_duplicate_slugs() -> None:
    statuses = [
        Hub3Status(
            device_id="AABBCC112233",
            device_name="hub3",
            temperature=20.0,
            humidity=40,
            light_level=5,
        ),
        Hub3Status(
            device_id="DDEEFF445566",
            device_name="hub3",
            temperature=21.0,
            humidity=45,
            light_level=6,
        ),
    ]

    entries = build_metric_entries(statuses, timestamp=1)

    names = {e["name"] for e in entries}
    assert "switchbot.hub3.hub3_2233.temperature" in names
    assert "switchbot.hub3.hub3_5566.temperature" in names
