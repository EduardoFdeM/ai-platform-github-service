import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from urllib.parse import urlsplit

import requests
from django.conf import settings
from django.db import connection


def _result(status: str, detail: str | None = None) -> dict:
    value = {"status": status}
    if detail:
        value["detail"] = detail
    return value


def database_check() -> dict:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return _result("down", "database query failed")
    return _result("up")


def schema_check() -> dict:
    try:
        table = "auth_service_authauditlog"
        if table not in connection.introspection.table_names():
            return _result("down", "auth schema migration is pending")
    except Exception:
        return _result("down", "database schema inspection failed")
    return _result("up")


def readiness_report() -> dict:
    checks = {"database": database_check(), "schema": schema_check()}
    ready = all(check["status"] == "up" for check in checks.values())
    return {"status": "ready" if ready else "not_ready", "checks": checks}


def _probe_internal_service(
    service_id: str,
    name: str,
    base_url: str,
    timeout: int,
    ok_detail: str,
) -> dict:
    if not base_url:
        return {
            "id": service_id,
            "name": name,
            "role": "core",
            "status": "not_configured",
            "latency_ms": None,
            "detail": "URL do microsserviço não configurada neste ambiente.",
        }
    started = time.monotonic()
    try:
        response = requests.get(f"{base_url}/api/v1/health", timeout=timeout)
        latency = round((time.monotonic() - started) * 1000, 1)
        if response.status_code == 200:
            return {
                "id": service_id,
                "name": name,
                "role": "core",
                "status": "up",
                "latency_ms": latency,
                "detail": ok_detail,
            }
        detail = f"Serviço retornou HTTP {response.status_code}."
    except requests.RequestException:
        latency = round((time.monotonic() - started) * 1000, 1)
        detail = f"Microsserviço {name} inacessível."
    return {
        "id": service_id,
        "name": name,
        "role": "core",
        "status": "down",
        "latency_ms": latency,
        "detail": detail,
    }


def _probe_module1_auth(timeout: int) -> dict:
    started = time.monotonic()
    try:
        response = requests.get(settings.MODULE1_JWKS_URL, timeout=timeout)
        latency = round((time.monotonic() - started) * 1000, 1)
        if response.status_code == 200:
            return {
                "id": "module1_auth",
                "name": "Módulo 1 · Autenticação (JWKS)",
                "role": "dependency_with_fallback",
                "status": "up",
                "latency_ms": latency,
                "detail": "Serviço de identidade e chaves públicas RS256 respondendo normalmente.",
            }
        detail = f"JWKS retornou HTTP {response.status_code}."
    except requests.RequestException:
        latency = round((time.monotonic() - started) * 1000, 1)
        detail = "Serviço de autenticação do Módulo 1 inacessível."
    fallback_note = (
        " Fallback automático de contingência está ativo."
        if settings.MODULE1_FALLBACK_ENABLED
        else " Fallback desativado."
    )
    return {
        "id": "module1_auth",
        "name": "Módulo 1 · Autenticação (JWKS)",
        "role": "dependency_with_fallback",
        "status": "down",
        "latency_ms": latency,
        "detail": f"{detail}{fallback_note}",
    }


def _probe_module1_projects(timeout: int) -> dict:
    started = time.monotonic()
    try:
        response = requests.get(f"{settings.MODULE1_PROJECTS_BASE_URL}/health/ready", timeout=timeout)
        latency = round((time.monotonic() - started) * 1000, 1)
        if response.status_code < 500:
            return {
                "id": "module1_projects",
                "name": "Módulo 1 · Projetos",
                "role": "dependency_with_fallback",
                "status": "up",
                "latency_ms": latency,
                "detail": "API de projetos do Módulo 1 acessível.",
            }
        detail = f"Projetos do M1 retornou HTTP {response.status_code}."
    except requests.RequestException:
        latency = round((time.monotonic() - started) * 1000, 1)
        detail = "Serviço de projetos do Módulo 1 inacessível."
    fallback_note = (
        " Projetos em contingência disponíveis."
        if settings.MODULE1_FALLBACK_ENABLED
        else ""
    )
    return {
        "id": "module1_projects",
        "name": "Módulo 1 · Projetos",
        "role": "dependency_with_fallback",
        "status": "down",
        "latency_ms": latency,
        "detail": f"{detail}{fallback_note}",
    }


def _probe_github_api(timeout: int) -> dict:
    started = time.monotonic()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    default_token = getattr(settings, "GITHUB_DEFAULT_TOKEN", "")
    if default_token:
        headers["Authorization"] = f"Bearer {default_token}"
    try:
        response = requests.get(
            f"{settings.GITHUB_API_URL.rstrip('/')}/meta",
            headers=headers,
            timeout=timeout,
            verify=settings.GITHUB_CA_BUNDLE,
        )
        latency = round((time.monotonic() - started) * 1000, 1)
        if response.status_code in (403, 429) and response.headers.get("X-RateLimit-Remaining") == "0":
            return {
                "id": "github_api",
                "name": "GitHub REST API",
                "role": "external",
                "status": "degraded",
                "latency_ms": latency,
                "detail": "Limite de consultas públicas do GitHub atingido neste IP; configure GITHUB_DEFAULT_TOKEN.",
            }
        if response.status_code < 500:
            return {
                "id": "github_api",
                "name": "GitHub REST API",
                "role": "external",
                "status": "up",
                "latency_ms": latency,
                "detail": "Sincronização REST e metadados do GitHub acessíveis.",
            }
        detail = f"GitHub API retornou HTTP {response.status_code}."
    except requests.RequestException:
        latency = round((time.monotonic() - started) * 1000, 1)
        detail = "Não foi possível contatar a API REST do GitHub."
    return {
        "id": "github_api",
        "name": "GitHub REST API",
        "role": "external",
        "status": "down",
        "latency_ms": latency,
        "detail": detail,
    }


def _probe_module6(timeout: int) -> dict:
    if not settings.MODULE6_NOTIFICATIONS_ENABLED or not settings.MODULE6_INTEGRATION_KEY:
        return {
            "id": "module6_notifications",
            "name": "Módulo 6 · Central de Notificações",
            "role": "optional_isolated",
            "status": "not_configured",
            "latency_ms": None,
            "detail": "Envio opt-in desabilitado; eventos permanecem registrados no serviço de sync.",
        }
    parsed = urlsplit(settings.MODULE6_NOTIFICATIONS_URL)
    probe_url = f"{parsed.scheme}://{parsed.netloc}/health"
    started = time.monotonic()
    try:
        response = requests.get(probe_url, timeout=timeout)
        latency = round((time.monotonic() - started) * 1000, 1)
        if response.status_code < 500:
            return {
                "id": "module6_notifications",
                "name": "Módulo 6 · Central de Notificações",
                "role": "optional_isolated",
                "status": "up",
                "latency_ms": latency,
                "detail": "Central de notificações acessível; envio opt-in ativo.",
            }
        detail = f"Central do M6 retornou HTTP {response.status_code}; falhas são isoladas no M2."
    except requests.RequestException:
        latency = round((time.monotonic() - started) * 1000, 1)
        detail = "Central do M6 inacessível; sincronizações e webhooks continuam isolados."
    return {
        "id": "module6_notifications",
        "name": "Módulo 6 · Central de Notificações",
        "role": "optional_isolated",
        "status": "degraded",
        "latency_ms": latency,
        "detail": detail,
    }


def modules_health_report() -> dict:
    timeout = int(getattr(settings, "MODULE1_HEALTH_TIMEOUT", 3))
    started_core = time.monotonic()
    core_readiness = readiness_report()
    core_latency = round((time.monotonic() - started_core) * 1000, 1)
    auth_gw_item = {
        "id": "module2_auth_gateway",
        "name": "Módulo 2 · Auth & Projects Service",
        "role": "core",
        "status": "up" if core_readiness["status"] == "ready" else "down",
        "latency_ms": core_latency,
        "detail": (
            "Proxy M1, contingência HS256 e auditoria operacionais."
            if core_readiness["status"] == "ready"
            else "Falha de prontidão interna."
        ),
    }

    with ThreadPoolExecutor(max_workers=6) as executor:
        f_sync = executor.submit(
            _probe_internal_service,
            "module2_sync",
            "Módulo 2 · GitHub Sync Service",
            settings.SYNC_SERVICE_URL,
            timeout,
            "Ingestão GitHub, webhooks HMAC e banco sync operacionais.",
        )
        f_intel = executor.submit(
            _probe_internal_service,
            "module2_intelligence",
            "Módulo 2 · Intelligence & IA Service",
            settings.INTELLIGENCE_SERVICE_URL,
            timeout,
            "Análise de clareza, gargalos e insights IA operacionais.",
        )
        f_auth = executor.submit(_probe_module1_auth, timeout)
        f_projects = executor.submit(_probe_module1_projects, timeout)
        f_github = executor.submit(_probe_github_api, timeout)
        f_m6 = executor.submit(_probe_module6, timeout)
        sync_item = f_sync.result()
        intel_item = f_intel.result()
        m1_auth = f_auth.result()
        m1_projects = f_projects.result()
        github_item = f_github.result()
        m6_item = f_m6.result()

    if settings.AI_INSIGHTS_ENABLED and settings.AI_PROVIDER_URL:
        ai_item = {
            "id": "ai_insights",
            "name": "IA Externa (Insights)",
            "role": "optional_isolated",
            "status": "configured",
            "latency_ms": None,
            "detail": f"Provedor ({settings.AI_PROVIDER_MODEL}) habilitado no serviço de inteligência.",
        }
    else:
        ai_item = {
            "id": "ai_insights",
            "name": "IA Externa (Insights)",
            "role": "optional_isolated",
            "status": "not_configured",
            "latency_ms": None,
            "detail": "Motor determinístico local ativo (deterministic-v1).",
        }

    modules = [auth_gw_item, sync_item, intel_item, m1_auth, m1_projects, github_item, m6_item, ai_item]
    core_down = any(m["role"] == "core" and m["status"] == "down" for m in modules)
    any_degraded = any(m["status"] in {"down", "degraded"} for m in modules)
    overall_status = "down" if core_down else ("degraded" if any_degraded else "operational")

    return {
        "checked_at": datetime.now(UTC).isoformat(),
        "overall_status": overall_status,
        "fallback_enabled": settings.MODULE1_FALLBACK_ENABLED,
        "modules": modules,
    }
