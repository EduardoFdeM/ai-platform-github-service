"""Cliente HTTP entre auth-projects-service e github-sync-service."""

from __future__ import annotations

import uuid

import requests
from django.conf import settings


class SyncServiceError(RuntimeError):
    """Raised when github-sync-service cannot verify repository links safely."""


def _headers(token: str | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def has_linked_repositories(token: str | None, project_id: uuid.UUID) -> bool:
    base_url = getattr(settings, "SYNC_SERVICE_URL", "")
    if not base_url:
        return False
    timeout = int(getattr(settings, "MODULE1_HEALTH_TIMEOUT", 3))
    try:
        response = requests.get(
            f"{base_url}/api/v1/repositories",
            params={"project_id": str(project_id)},
            headers=_headers(token),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise SyncServiceError("Não foi possível consultar vínculos no serviço de sincronização.") from exc
    if response.status_code >= 400:
        raise SyncServiceError(f"Serviço de sincronização retornou HTTP {response.status_code}.")
    items = response.json()
    return isinstance(items, list) and len(items) > 0


def list_repositories_for_fallback(token: str | None) -> list[dict]:
    base_url = getattr(settings, "SYNC_SERVICE_URL", "")
    if not base_url:
        return []
    timeout = int(getattr(settings, "MODULE1_HEALTH_TIMEOUT", 3))
    try:
        response = requests.get(
            f"{base_url}/api/v1/repositories",
            headers=_headers(token),
            timeout=timeout,
        )
        if response.status_code == 200:
            data = response.json()
            if isinstance(data, list):
                return data
    except (requests.RequestException, ValueError):
        pass
    return []
