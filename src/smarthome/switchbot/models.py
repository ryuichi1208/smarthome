from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DeviceInfo:
    device_id: str
    device_name: str
    device_type: str


@dataclass(frozen=True)
class Hub3Status:
    device_id: str
    device_name: str
    temperature: float
    humidity: int
    light_level: int
