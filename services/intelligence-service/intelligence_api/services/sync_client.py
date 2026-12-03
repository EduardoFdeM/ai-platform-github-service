"""Cliente HTTP REST para consumir metadados e commits do github-sync-service."""

from __future__ import annotations

from datetime import timedelta

import requests
from django.conf import settings
from django.utils import timezone

from ..observability import correlation_id_var


class RepositoryNotFoundError(LookupError):
    """Repositório inexistente ou inacessível para o usuário autenticado."""


class SyncServiceUnavailableError(RuntimeError):
    """Erro transitório ou indisponibilidade do github-sync-service."""


class SyncAuthError(PermissionError):
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _headers(token: str | None) -> dict[str, str]:
    headers: dict[str, str] = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    corr = correlation_id_var.get()
    if corr:
        headers["X-Request-ID"] = corr
    return headers


def fetch_repository_and_commits(repository_id: int, *, days: int, token: str | None) -> tuple[dict, list[dict]]:
    base_url = getattr(settings, "SYNC_SERVICE_URL", "").strip().rstrip("/")
    if not base_url:
        raise SyncServiceUnavailableError("SYNC_SERVICE_URL não configurado neste microsserviço.")

    timeout = int(getattr(settings, "SYNC_SERVICE_TIMEOUT", 5))
    headers = _headers(token)

    try:
        repo_res = requests.get(f"{base_url}/api/v1/repositories/{repository_id}", headers=headers, timeout=timeout)
    except requests.RequestException as exc:
        raise SyncServiceUnavailableError("Não foi possível consultar o serviço de sincronização.") from exc

    if repo_res.status_code == 404:
        raise RepositoryNotFoundError("Repositório não encontrado.")
    if repo_res.status_code in (401, 403):
        raise SyncAuthError(repo_res.status_code, "Sessão sem autorização para consultar o repositório.")
    if repo_res.status_code >= 400:
        raise SyncServiceUnavailableError(f"Serviço de sincronização retornou HTTP {repo_res.status_code}.")

    repo_data = repo_res.json()
    since_iso = (timezone.now() - timedelta(days=days)).isoformat()
    commits: list[dict] = []

    for page in range(1, 6):
        try:
            commits_res = requests.get(
                f"{base_url}/api/v1/commits",
                params={"repository_id": repository_id, "since": since_iso, "page_size": 200, "page": page},
                headers=headers,
                timeout=timeout,
            )
        except requests.RequestException as exc:
            raise SyncServiceUnavailableError("Falha ao carregar commits no serviço de sincronização.") from exc

        if commits_res.status_code == 404:
            raise RepositoryNotFoundError("Repositório não encontrado.")
        if commits_res.status_code in (401, 403):
            raise SyncAuthError(commits_res.status_code, "Sessão sem autorização para listar commits.")
        if commits_res.status_code >= 400:
            raise SyncServiceUnavailableError(f"Listagem de commits retornou HTTP {commits_res.status_code}.")

        payload = commits_res.json()
        page_items = payload.get("results", []) if isinstance(payload, dict) else []
        commits.extend(page_items)
        if not isinstance(payload, dict) or not payload.get("next"):
            break

    return repo_data, commits
