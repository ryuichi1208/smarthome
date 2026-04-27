from __future__ import annotations

from functools import cached_property

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    switchbot_token: SecretStr = Field(..., alias="SWITCHBOT_TOKEN")
    switchbot_secret: SecretStr = Field(..., alias="SWITCHBOT_SECRET")
    switchbot_hub3_device_ids_raw: str = Field(..., alias="SWITCHBOT_HUB3_DEVICE_IDS")

    mackerel_api_key: SecretStr = Field(..., alias="MACKEREL_API_KEY")
    mackerel_service_name: str = Field(..., alias="MACKEREL_SERVICE_NAME")

    circulator_device_id: str | None = Field(default=None, alias="SWITCHBOT_CIRCULATOR_DEVICE_ID")

    log_level: str = Field(default="INFO", alias="SMARTHOME_LOG_LEVEL")
    http_timeout: float = Field(default=10.0, alias="SMARTHOME_HTTP_TIMEOUT")
    run_interval: float = Field(default=60.0, alias="SMARTHOME_RUN_INTERVAL")

    @cached_property
    def switchbot_hub3_device_ids(self) -> list[str]:
        ids = [item.strip() for item in self.switchbot_hub3_device_ids_raw.split(",") if item.strip()]
        if not ids:
            msg = "SWITCHBOT_HUB3_DEVICE_IDS must contain at least one device id"
            raise ValueError(msg)
        return ids
