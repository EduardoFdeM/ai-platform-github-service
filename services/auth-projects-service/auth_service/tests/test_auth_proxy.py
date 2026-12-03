from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.core.cache import cache
from django.urls import reverse
from rest_framework.settings import api_settings

from auth_service.models import AuthAuditLog
from auth_service.services.platform import PlatformServiceError
from auth_service.services.sync_client import SyncServiceError

pytestmark = pytest.mark.django_db


@pytest.fixture
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(signing_key, subject, *, audience="engenharia-software-api", expires_in=1800):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(subject),
            "iss": "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io",
            "aud": audience,
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "jti": str(uuid4()),
        },
        signing_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )


def _enable_auth(settings):
    settings.MODULE1_AUTH_REQUIRED = True
    settings.MODULE1_JWT_ISSUER = "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io"
    settings.MODULE1_JWT_AUDIENCE = "engenharia-software-api"


def _fake_jwks(signing_key):
    return SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=signing_key.public_key()))


def test_project_deletion_checks_sync_service_over_http(client, settings, signing_key):
    _enable_auth(settings)
    owner = uuid4()
    project_id = uuid4()
    bearer = _token(signing_key, owner)

    with (
        patch("auth_service.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("auth_service.views.has_linked_repositories", return_value=False),
        patch("auth_service.views.delete_project") as delete_project,
    ):
        response = client.delete(
            reverse("platform-project-detail", kwargs={"project_id": project_id}),
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert response.status_code == 204
    delete_project.assert_called_once_with(bearer, project_id)


def test_project_deletion_blocks_when_sync_service_reports_links(client, settings, signing_key):
    _enable_auth(settings)
    owner = uuid4()
    project_id = uuid4()
    bearer = _token(signing_key, owner)

    with (
        patch("auth_service.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("auth_service.views.has_linked_repositories", return_value=True),
        patch("auth_service.views.delete_project") as delete_project,
    ):
        response = client.delete(
            reverse("platform-project-detail", kwargs={"project_id": project_id}),
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert response.status_code == 409
    assert response.json()["code"] == "project_has_github_links"
    delete_project.assert_not_called()


def test_project_deletion_fails_closed_when_sync_service_is_unreachable(client, settings, signing_key):
    _enable_auth(settings)
    bearer = _token(signing_key, uuid4())

    with (
        patch("auth_service.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("auth_service.views.has_linked_repositories", side_effect=SyncServiceError("down")),
    ):
        response = client.delete(
            reverse("platform-project-detail", kwargs={"project_id": uuid4()}),
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert response.status_code == 503
    assert response.json()["code"] == "sync_service_unavailable"


def test_public_platform_auth_proxy_is_rate_limited(client, settings):
    cache.clear()
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": {
            **settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
            "platform_auth": "1/minute",
        },
    }
    api_settings.reload()
    payload = {
        "email": "rate-limit@example.com",
        "display_name": "Rate Limit",
        "password": "safe-test-password",
    }

    try:
        with patch("auth_service.views.register_user", return_value={"message": "created"}):
            first = client.post(reverse("platform-register"), payload)
            second = client.post(reverse("platform-register"), payload)
    finally:
        api_settings.reload()
        cache.clear()

    assert first.status_code == 200
    assert second.status_code == 429
    assert AuthAuditLog.objects.filter(event_type="register", auth_mode="module1").count() == 1


def test_login_issues_fallback_and_queries_sync_repositories_via_http(client, settings):
    _enable_auth(settings)
    settings.MODULE1_FALLBACK_ENABLED = True
    project_id = str(uuid4())

    with patch(
        "auth_service.views.issue_token",
        side_effect=PlatformServiceError(503, {"detail": "M1 indisponível"}),
    ):
        token_res = client.post(
            reverse("platform-token"),
            {"email": "eduardo@mackenzie.br", "password": "any-password"},
            content_type="application/json",
        )

    assert token_res.status_code == 200
    assert token_res.json()["auth_mode"] == "fallback"
    bearer = token_res.json()["access_token"]
    assert AuthAuditLog.objects.filter(event_type="token", auth_mode="fallback").exists()

    with patch(
        "auth_service.services.fallback_auth.list_repositories_for_fallback",
        return_value=[{"id": 1, "name": "demo-repo", "full_name": "team/demo-repo", "project_id": project_id}],
    ):
        projects_res = client.get(reverse("platform-projects"), HTTP_AUTHORIZATION=f"Bearer {bearer}")
    me_res = client.get(reverse("platform-me"), HTTP_AUTHORIZATION=f"Bearer {bearer}")

    assert me_res.status_code == 200
    assert me_res.json()["auth_mode"] == "fallback"
    assert projects_res.status_code == 200
    assert projects_res.json()["items"][0]["id"] == project_id


def test_invalid_credentials_do_not_trigger_fallback(client, settings):
    settings.MODULE1_FALLBACK_ENABLED = True
    with patch(
        "auth_service.views.issue_token",
        side_effect=PlatformServiceError(401, {"detail": "Credenciais inválidas."}),
    ):
        res = client.post(
            reverse("platform-token"),
            {"email": "eduardo@mackenzie.br", "password": "wrong-password"},
            content_type="application/json",
        )

    assert res.status_code == 401


def test_cors_preflight_allows_configured_origin(client, settings):
    settings.CORS_ALLOWED_ORIGINS = ["https://m2-frontend.azurestaticapps.net"]

    response = client.options(
        reverse("modules-health"),
        HTTP_ORIGIN="https://m2-frontend.azurestaticapps.net",
    )

    assert response.status_code == 204
    assert response.headers["Access-Control-Allow-Origin"] == "https://m2-frontend.azurestaticapps.net"


def test_sync_client_checks_links_and_fallback_repositories(settings):
    import requests as req

    from auth_service.services.sync_client import has_linked_repositories, list_repositories_for_fallback

    settings.SYNC_SERVICE_URL = ""
    assert has_linked_repositories("tok", uuid4()) is False
    assert list_repositories_for_fallback("tok") == []

    settings.SYNC_SERVICE_URL = "http://sync:8002"
    ok = SimpleNamespace(status_code=200, json=lambda: [{"id": 1}])
    with patch("auth_service.services.sync_client.requests.get", return_value=ok):
        assert has_linked_repositories("tok", uuid4()) is True
        assert len(list_repositories_for_fallback("tok")) == 1

    with patch("auth_service.services.sync_client.requests.get", side_effect=req.Timeout("slow")):
        with pytest.raises(SyncServiceError):
            has_linked_repositories("tok", uuid4())
        assert list_repositories_for_fallback("tok") == []


def test_platform_service_handles_http_errors_and_timeouts(settings):
    import requests as req

    from auth_service.services import platform as p

    settings.MODULE1_AUTH_BASE_URL = "http://m1-auth"
    settings.MODULE1_PROJECTS_BASE_URL = "http://m1-projects"
    with patch("auth_service.services.platform.requests.request", side_effect=req.ConnectionError("down")):
        with pytest.raises(PlatformServiceError) as exc:
            p.current_user("tok")
        assert exc.value.status_code == 503

    bad = SimpleNamespace(status_code=400, json=lambda: (_ for _ in ()).throw(ValueError("bad")))
    with patch("auth_service.services.platform.requests.request", return_value=bad):
        with pytest.raises(PlatformServiceError) as exc2:
            p.list_projects("tok")
        assert exc2.value.status_code == 400


def test_projects_create_and_fallback_me_paths(client, settings, signing_key):
    _enable_auth(settings)
    settings.MODULE1_FALLBACK_ENABLED = True
    owner = uuid4()
    bearer = _token(signing_key, owner)

    with (
        patch("auth_service.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("auth_service.views.create_project", return_value={"id": str(uuid4()), "name": "P1"}),
    ):
        created = client.post(
            reverse("platform-projects"),
            {"name": "P1", "description": "desc"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )
    assert created.status_code == 201

    with (
        patch("auth_service.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("auth_service.views.current_user", side_effect=PlatformServiceError(503, {"detail": "down"})),
        patch("auth_service.views.create_project", side_effect=PlatformServiceError(503, {"detail": "down"})),
    ):
        me_fb = client.get(reverse("platform-me"), HTTP_AUTHORIZATION=f"Bearer {bearer}")
        proj_fb = client.post(
            reverse("platform-projects"),
            {"name": "Local"},
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert me_fb.status_code == 200
    assert me_fb.json()["auth_mode"] == "fallback"
    assert proj_fb.status_code == 201

