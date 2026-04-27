from __future__ import annotations

import base64
import hashlib
import hmac
import time
import uuid
from typing import Any

import httpx

from smarthome.switchbot.models import DeviceInfo, Hub3Status

API_BASE_URL = "https://api.switch-bot.com"
HUB3_DEVICE_TYPE = "Hub 3"


class SwitchBotAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, api_status: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.api_status = api_status


class SwitchBotClient:
    def __init__(
        self,
        token: str,
        secret: str,
        *,
        timeout: float = 10.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._token = token
        self._secret = secret
        self._owns_client = client is None
        self._client = client or httpx.Client(base_url=API_BASE_URL, timeout=timeout)

    def __enter__(self) -> SwitchBotClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _build_headers(self) -> dict[str, str]:
        t = str(int(time.time() * 1000))
        nonce = str(uuid.uuid4())
        message = f"{self._token}{t}{nonce}".encode()
        signature = base64.b64encode(
            hmac.new(self._secret.encode("utf-8"), message, hashlib.sha256).digest()
        ).decode("utf-8")
        return {
            "Authorization": self._token,
            "sign": signature,
            "t": t,
            "nonce": nonce,
            "Content-Type": "application/json; charset=utf-8",
        }

    def _get(self, path: str) -> dict[str, Any]:
        try:
            response = self._client.get(path, headers=self._build_headers())
        except httpx.HTTPError as exc:
            raise SwitchBotAPIError(f"network error calling {path}: {exc}") from exc

        if response.status_code >= 400:
            raise SwitchBotAPIError(
                f"HTTP {response.status_code} from {path}: {response.text[:200]}",
                status_code=response.status_code,
            )

        payload = response.json()
        api_status = payload.get("statusCode")
        if api_status != 100:
            raise SwitchBotAPIError(
                f"SwitchBot API error from {path}: statusCode={api_status} message={payload.get('message')!r}",
                api_status=api_status,
            )
        body = payload.get("body")
        if not isinstance(body, dict):
            raise SwitchBotAPIError(f"unexpected body shape from {path}: {body!r}")
        return body

    def list_devices(self) -> list[DeviceInfo]:
        body = self._get("/v1.1/devices")
        devices_raw = body.get("deviceList") or []
        result: list[DeviceInfo] = []
        for entry in devices_raw:
            device_id = entry.get("deviceId")
            device_type = entry.get("deviceType")
            device_name = entry.get("deviceName") or device_id or ""
            if not device_id or not device_type:
                continue
            result.append(DeviceInfo(device_id=device_id, device_name=device_name, device_type=device_type))
        return result

    def send_command(
        self,
        device_id: str,
        *,
        command: str,
        parameter: str = "default",
        command_type: str = "command",
    ) -> dict[str, Any]:
        path = f"/v1.1/devices/{device_id}/commands"
        payload = {"commandType": command_type, "command": command, "parameter": parameter}
        try:
            response = self._client.post(path, headers=self._build_headers(), json=payload)
        except httpx.HTTPError as exc:
            raise SwitchBotAPIError(f"network error calling {path}: {exc}") from exc

        if response.status_code >= 400:
            raise SwitchBotAPIError(
                f"HTTP {response.status_code} from {path}: {response.text[:200]}",
                status_code=response.status_code,
            )

        body = response.json()
        api_status = body.get("statusCode")
        if api_status != 100:
            raise SwitchBotAPIError(
                f"SwitchBot API error from {path}: statusCode={api_status} message={body.get('message')!r}",
                api_status=api_status,
            )
        return body

    def get_hub3_status(self, device_id: str, device_name: str) -> Hub3Status:
        body = self._get(f"/v1.1/devices/{device_id}/status")
        try:
            return Hub3Status(
                device_id=device_id,
                device_name=device_name,
                temperature=float(body["temperature"]),
                humidity=int(body["humidity"]),
                light_level=int(body["lightLevel"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise SwitchBotAPIError(
                f"unexpected hub3 status payload for {device_id}: {body!r}"
            ) from exc
