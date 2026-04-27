from __future__ import annotations

import re
from collections.abc import Iterable

from smarthome.switchbot.models import Hub3Status

METRIC_PREFIX = "switchbot.hub3"
HUB3_FIELDS: tuple[tuple[str, str], ...] = (
    ("temperature", "temperature"),
    ("humidity", "humidity"),
    ("light_level", "lightLevel"),
)

_NON_SLUG = re.compile(r"[^a-z0-9_]+")
_REPEAT_UNDERSCORE = re.compile(r"_+")


def slugify_device_label(name: str) -> str:
    lowered = name.strip().lower()
    replaced = _NON_SLUG.sub("_", lowered)
    collapsed = _REPEAT_UNDERSCORE.sub("_", replaced).strip("_")
    return collapsed or "unnamed"


def disambiguate_labels(labels: dict[str, str]) -> dict[str, str]:
    """`labels` maps device_id -> raw slug. Returns device_id -> unique label."""
    counts: dict[str, int] = {}
    for slug in labels.values():
        counts[slug] = counts.get(slug, 0) + 1

    result: dict[str, str] = {}
    for device_id, slug in labels.items():
        if counts[slug] > 1:
            suffix = device_id[-4:].lower() if len(device_id) >= 4 else device_id.lower()
            result[device_id] = f"{slug}_{suffix}"
        else:
            result[device_id] = slug
    return result


def build_metric_entries(
    statuses: Iterable[Hub3Status],
    timestamp: int,
) -> list[dict[str, object]]:
    statuses_list = list(statuses)
    raw_labels = {s.device_id: slugify_device_label(s.device_name) for s in statuses_list}
    labels = disambiguate_labels(raw_labels)

    entries: list[dict[str, object]] = []
    for status in statuses_list:
        label = labels[status.device_id]
        for attr_name, metric_field in HUB3_FIELDS:
            value = getattr(status, attr_name)
            entries.append(
                {
                    "name": f"{METRIC_PREFIX}.{label}.{metric_field}",
                    "time": timestamp,
                    "value": value,
                }
            )
    return entries
