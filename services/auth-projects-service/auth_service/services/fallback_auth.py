"""Contingência local para manter a operação ativa caso o Módulo 1 caia."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from django.conf import settings
from django.utils import timezone
from jwt import InvalidTokenError

from .platform import PlatformServiceError
from .sync_client import list_repositories_for_fallback

FALLBACK_ISSUER = "m2-local-fallback"
DEFAULT_FALLBACK_PROJECT_ID = uuid.UUID("00000000-0000-4000-8000-000000000002")
UNAVAILABLE_STATUSES = frozenset({502, 503, 504})


def _signing_key() -> str:
    secret = getattr(settings, "FALLBACK_SIGNING_SECRET", "") or settings.SECRET_KEY
    return hashlib.sha256(f"m2-fallback:{secret}".encode()).hexdigest()


def is_module1_unavailable(exc: PlatformServiceError) -> bool:
    return bool(settings.MODULE1_FALLBACK_ENABLED and exc.status_code in UNAVAILABLE_STATUSES)


def _display_name_from_email(email: str) -> str:
    local_part = email.split("@", 1)[0].replace(".", " ").replace("_", " ").strip()
    return (local_part.title() or "Usuario Contingencia")[:120]


def issue_fallback_token(email: str, display_name: str | None = None) -> dict:
    normalized_email = email.strip().lower()
    user_id = uuid.uuid5(uuid.NAMESPACE_DNS, f"m2-fallback:{normalized_email}")
    name = (display_name or _display_name_from_email(normalized_email)).strip()[:120]
    now = datetime.now(UTC)
    ttl = int(settings.MODULE1_FALLBACK_TTL_SECONDS)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "iss": FALLBACK_ISSUER,
            "aud": settings.MODULE1_JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(seconds=ttl),
            "jti": str(uuid.uuid4()),
            "auth_mode": "fallback",
            "email": normalized_email,
            "display_name": name,
        },
        _signing_key(),
        algorithm="HS256",
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": ttl,
        "auth_mode": "fallback",
    }


def decode_fallback_token(token: str) -> dict | None:
    if not settings.MODULE1_FALLBACK_ENABLED:
        return None
    try:
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "HS256":
            return None
        claims = jwt.decode(
            token,
            _signing_key(),
            algorithms=["HS256"],
            audience=settings.MODULE1_JWT_AUDIENCE,
            issuer=FALLBACK_ISSUER,
            options={"require": ["sub", "iss", "aud", "iat", "exp", "jti", "auth_mode"]},
        )
    except InvalidTokenError:
        return None
    if claims.get("auth_mode") != "fallback":
        return None
    return claims


def fallback_user_from_claims(principal_id: uuid.UUID, claims: dict) -> dict:
    return {
        "id": str(principal_id),
        "email": claims.get("email") or f"usuario-{str(principal_id)[:8]}@contingencia.local",
        "display_name": claims.get("display_name") or "Modo Contingência (M2)",
        "is_active": True,
        "created_at": timezone.now().isoformat(),
        "auth_mode": claims.get("auth_mode", "fallback"),
    }


def fallback_projects_for_user(token: str | None, principal_id: uuid.UUID) -> dict:
    repos = list_repositories_for_fallback(token)
    grouped: dict[str, list[dict]] = {}
    for repo in repos:
        pid = str(repo.get("project_id") or DEFAULT_FALLBACK_PROJECT_ID)
        grouped.setdefault(pid, []).append(repo)

    items = []
    for pid, group_repos in grouped.items():
        first_name = group_repos[0].get("name") or "repositório"
        suffix = f" +{len(group_repos) - 1}" if len(group_repos) > 1 else ""
        names = ", ".join(str(item.get("full_name") or item.get("name") or "repo") for item in group_repos[:3])
        items.append(
            {
                "id": pid,
                "owner_id": str(principal_id),
                "name": f"Projeto {first_name}{suffix} (Contingência)",
                "description": f"Contexto local de contingência ({names}).",
                "created_at": timezone.now().isoformat(),
            }
        )

    if not items:
        items.append(
            {
                "id": str(DEFAULT_FALLBACK_PROJECT_ID),
                "owner_id": str(principal_id),
                "name": "Projeto Local · Modo Contingência",
                "description": "Projeto local temporário enquanto o Módulo 1 está indisponível.",
                "created_at": timezone.now().isoformat(),
            }
        )

    return {
        "items": items,
        "total": len(items),
        "limit": 100,
        "offset": 0,
        "fallback": True,
    }


def create_fallback_project(principal_id: uuid.UUID, payload: dict) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "owner_id": str(principal_id),
        "name": payload["name"],
        "description": payload.get("description", ""),
        "created_at": timezone.now().isoformat(),
    }
