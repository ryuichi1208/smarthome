from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

import httpx

API_BASE_URL = "https://api.mackerelio.com"
DEFAULT_MAX_RETRIES = 3
DEFAULT_BACKOFF_SECONDS = 1.0


class MackerelAPIError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class MackerelClient:
    def __init__(
        self,
        api_key: str,
        *,
        timeout: float = 10.0,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_seconds: float = DEFAULT_BACKOFF_SECONDS,
        client: httpx.Client | None = None,
        sleep: Any = time.sleep,
    ) -> None:
        self._api_key = api_key
        self._max_retries = max_retries
        self._backoff_seconds = backoff_seconds
        self._sleep = sleep
        self._owns_client = client is None
        self._client = client or httpx.Client(base_url=API_BASE_URL, timeout=timeout)

    def __enter__(self) -> MackerelClient:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _headers(self) -> dict[str, str]:
        return {"X-Api-Key": self._api_key, "Content-Type": "application/json"}

    def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: object | None = None,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self._max_retries):
            try:
                response = self._client.request(
                    method,
                    path,
                    json=json_body if json_body is not None else None,
                    headers=self._headers(),
                )
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt + 1 < self._max_retries:
                    self._sleep(self._backoff_seconds * (2**attempt))
                    continue
                raise MackerelAPIError(f"network error calling {method} {path}: {exc}") from exc

            if 200 <= response.status_code < 300:
                return response

            if 400 <= response.status_code < 500:
                raise MackerelAPIError(
                    f"HTTP {response.status_code} from Mackerel {method} {path}: {response.text[:200]}",
                    status_code=response.status_code,
                )

            last_exc = MackerelAPIError(
                f"HTTP {response.status_code} from Mackerel {method} {path}: {response.text[:200]}",
                status_code=response.status_code,
            )
            if attempt + 1 < self._max_retries:
                self._sleep(self._backoff_seconds * (2**attempt))
                continue
            raise last_exc

        # Defensive: loop should always return or raise.
        if last_exc is not None:
            raise MackerelAPIError(f"exhausted retries: {last_exc}") from last_exc
        raise MackerelAPIError("retry loop terminated without response")

    def post_service_metrics(
        self,
        service_name: str,
        metrics: Sequence[dict[str, object]],
    ) -> None:
        if not metrics:
            return
        self._request("POST", f"/api/v0/services/{service_name}/tsdb", json_body=list(metrics))

    def list_open_alerts(self) -> list[dict[str, Any]]:
        response = self._request("GET", "/api/v0/alerts")
        body = response.json()
        alerts = body.get("alerts", [])
        if not isinstance(alerts, list):
            raise MackerelAPIError(f"unexpected alerts payload: {body!r}")
        return alerts

    def list_dashboards(self) -> list[dict[str, Any]]:
        response = self._request("GET", "/api/v0/dashboards")
        body = response.json()
        dashboards = body.get("dashboards", [])
        if not isinstance(dashboards, list):
            raise MackerelAPIError(f"unexpected dashboards payload: {body!r}")
        return dashboards

    def create_dashboard(self, dashboard: dict[str, Any]) -> dict[str, Any]:
        response = self._request("POST", "/api/v0/dashboards", json_body=dashboard)
        return response.json()

    def update_dashboard(self, dashboard_id: str, dashboard: dict[str, Any]) -> dict[str, Any]:
        response = self._request(
            "PUT", f"/api/v0/dashboards/{dashboard_id}", json_body=dashboard
        )
        return response.json()
