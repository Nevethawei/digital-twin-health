"""Async HTTP-only client for the HealthSync backend REST API."""

from urllib.parse import quote
from typing import Optional

import httpx

from . import config


class ApiError(RuntimeError):
    """Backend request failed or returned an unexpected response."""


class ApiNotFoundError(ApiError):
    """The requested patient or Telegram mapping does not exist."""


class ApiClient:
    def __init__(
        self,
        base_url: str = config.API_BASE_URL,
        timeout: float = 15.0,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            transport=transport,
        )

    async def close(self) -> None:
        await self._client.aclose()

    async def _request(self, method: str, path: str, **kwargs):
        try:
            response = await self._client.request(method, path, **kwargs)
        except httpx.HTTPError as error:
            raise ApiError("The HealthSync backend could not be reached.") from error

        if response.status_code == 404:
            raise ApiNotFoundError("The requested patient or Telegram link was not found.")
        if response.is_error:
            detail = ""
            try:
                body = response.json()
                detail = body.get("detail", "") if isinstance(body, dict) else ""
            except ValueError:
                detail = ""
            message = f"HealthSync backend returned HTTP {response.status_code}."
            if detail:
                message = f"{message} {detail}"
            raise ApiError(message)

        try:
            return response.json()
        except ValueError as error:
            raise ApiError("The HealthSync backend returned an invalid response.") from error

    async def get_patient(self, patient_id: int) -> dict:
        return await self._request("GET", f"/api/patients/{int(patient_id)}")

    async def get_risk(self, patient_id: int) -> dict:
        return await self._request("GET", f"/api/patients/{int(patient_id)}/risk")

    async def get_explanation(self, patient_id: int, target: str) -> dict:
        return await self._request(
            "GET",
            f"/api/patients/{int(patient_id)}/explain",
            params={"target": target},
        )

    async def get_forecast(self, patient_id: int) -> list:
        return await self._request("GET", f"/api/patients/{int(patient_id)}/forecast")

    async def get_summary(self, patient_id: int) -> str:
        result = await self._request("GET", f"/api/patients/{int(patient_id)}/summary")
        return result["summary"]

    async def get_digital_twin(self, patient_id: int) -> dict:
        return await self._request("GET", f"/api/patients/{int(patient_id)}/digital-twin")

    async def get_twin_state(self, patient_id: int) -> dict:
        return await self._request("GET", f"/api/patients/{int(patient_id)}/twin-state")

    async def update_twin_state(self, patient_id: int, current: dict) -> dict:
        return await self._request(
            "PUT",
            f"/api/patients/{int(patient_id)}/twin-state",
            json={"current": current},
        )

    async def simulate_twin(self, patient_id: int, overrides: dict, horizon_label: str = "what-if") -> dict:
        return await self._request(
            "POST",
            f"/api/patients/{int(patient_id)}/twin-simulations",
            json={"overrides": overrides, "horizon_label": horizon_label},
        )

    async def get_twin_state_history(self, patient_id: int, limit: int = 5) -> list:
        return await self._request(
            "GET",
            f"/api/patients/{int(patient_id)}/twin-state/history",
            params={"limit": limit},
        )

    async def get_twin_simulation_history(self, patient_id: int, limit: int = 5) -> list:
        return await self._request(
            "GET",
            f"/api/patients/{int(patient_id)}/twin-simulations",
            params={"limit": limit},
        )

    async def add_note(self, patient_id: int, source: str, content: str) -> dict:
        return await self._request(
            "POST",
            f"/api/patients/{int(patient_id)}/notes",
            json={"source": source, "content": content},
        )

    async def add_health_record(self, patient_id: int, values: dict) -> dict:
        return await self._request(
            "POST",
            f"/api/patients/{int(patient_id)}/records",
            json=values,
        )

    async def get_wearable_history(self, patient_id: int) -> list:
        return await self._request("GET", f"/api/patients/{int(patient_id)}/wearable/history")

    async def add_wearable(self, patient_id: int, values: dict) -> dict:
        return await self._request(
            "POST",
            f"/api/patients/{int(patient_id)}/wearable",
            json=values,
        )

    async def sync_chat_link(self, chat_id: str, patient_id: int) -> dict:
        return await self._request(
            "PUT",
            f"/api/telegram-links/{quote(str(chat_id), safe='')}",
            json={"patient_id": int(patient_id)},
        )

    async def get_chat_link(self, chat_id: str) -> dict:
        return await self._request(
            "GET",
            f"/api/telegram-links/{quote(str(chat_id), safe='')}",
        )
