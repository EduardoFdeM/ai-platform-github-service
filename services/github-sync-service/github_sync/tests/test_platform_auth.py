import base64
import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.urls import reverse

from github_sync.models import Repository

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


def test_valid_module1_token_authenticates_and_filters_repositories(client, settings, signing_key):
    _enable_auth(settings)
    owner = uuid4()
    mine = Repository.objects.create(
        project_id=uuid4(), platform_user_id=owner, github_id=8101, owner="team", name="mine", webhook_secret=b"sec"
    )
    Repository.objects.create(
        project_id=uuid4(), platform_user_id=uuid4(), github_id=8102, owner="team", name="other", webhook_secret=b"sec"
    )
    bearer = _token(signing_key, owner)

    with patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)):
        response = client.get(reverse("repository-list"), HTTP_AUTHORIZATION=f"Bearer {bearer}")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [mine.id]


def test_invalid_audience_is_rejected(client, settings, signing_key):
    _enable_auth(settings)
    bearer = _token(signing_key, uuid4(), audience="wrong-audience")

    with patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)):
        response = client.get(reverse("repository-list"), HTTP_AUTHORIZATION=f"Bearer {bearer}")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_repository_creation_verifies_project_owner(client, settings, monkeypatch, signing_key):
    _enable_auth(settings)
    monkeypatch.setenv("CREDENTIAL_MASTER_KEY", base64.urlsafe_b64encode(b"0" * 32).decode())
    owner = uuid4()
    project_id = uuid4()
    bearer = _token(signing_key, owner)
    repo_data = {"id": 8201, "name": "repo", "owner": {"login": "team"}, "default_branch": "main"}

    with (
        patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("github_sync.views.get_project", return_value={"id": str(project_id), "owner_id": str(owner)}),
        patch("github_sync.views.GitHubClient.get_repository", return_value=repo_data),
        patch("github_sync.views.sync_repository_from_github", return_value=0),
    ):
        response = client.post(
            reverse("repository-list"),
            {
                "project_id": str(project_id),
                "url": "https://github.com/team/repo",
                "webhook_secret": "unique-webhook-secret",
            },
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert response.status_code == 201
    repository = Repository.objects.get(github_id=8201)
    assert repository.project_id == project_id
    assert repository.platform_user_id == owner
    assert response.json()["project_id"] == str(project_id)


def test_repository_creation_rejects_project_owned_by_another_user(client, settings, signing_key):
    _enable_auth(settings)
    owner = uuid4()
    project_id = uuid4()
    bearer = _token(signing_key, owner)

    with (
        patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)),
        patch("github_sync.views.get_project", return_value={"id": str(project_id), "owner_id": str(uuid4())}),
    ):
        response = client.post(
            reverse("repository-list"),
            {"project_id": str(project_id), "url": "team/repo", "webhook_secret": "unique-webhook-secret"},
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert response.status_code == 403
    assert response.json()["code"] == "project_access_denied"


def test_repository_detail_returns_owned_repo_and_hides_others(client, settings, signing_key):
    _enable_auth(settings)
    owner = uuid4()
    mine = Repository.objects.create(
        project_id=uuid4(), platform_user_id=owner, github_id=8401, owner="team", name="mine", webhook_secret=b"sec"
    )
    other = Repository.objects.create(
        project_id=uuid4(), platform_user_id=uuid4(), github_id=8402, owner="team", name="other", webhook_secret=b"sec"
    )
    bearer = _token(signing_key, owner)

    with patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)):
        own_res = client.get(
            reverse("repository-detail", kwargs={"pk": mine.id}), HTTP_AUTHORIZATION=f"Bearer {bearer}"
        )
        other_res = client.get(
            reverse("repository-detail", kwargs={"pk": other.id}), HTTP_AUTHORIZATION=f"Bearer {bearer}"
        )

    assert own_res.status_code == 200
    assert own_res.json()["full_name"] == "team/mine"
    assert other_res.status_code == 404


def test_fallback_hs256_token_is_accepted_by_sync_service(client, settings):
    _enable_auth(settings)
    settings.MODULE1_FALLBACK_ENABLED = True
    settings.FALLBACK_SIGNING_SECRET = "shared-test-secret"
    repo = Repository.objects.create(
        project_id=uuid4(),
        platform_user_id=uuid4(),
        github_id=8301,
        owner="team",
        name="demo-repo",
        webhook_secret=b"sec",
    )
    now = datetime.now(UTC)
    key = hashlib.sha256(b"m2-fallback:shared-test-secret").hexdigest()
    bearer = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": "m2-local-fallback",
            "aud": settings.MODULE1_JWT_AUDIENCE,
            "iat": now,
            "exp": now + timedelta(minutes=30),
            "jti": str(uuid4()),
            "auth_mode": "fallback",
        },
        key,
        algorithm="HS256",
    )

    repos_res = client.get(reverse("repository-list"), HTTP_AUTHORIZATION=f"Bearer {bearer}")

    assert repos_res.status_code == 200
    assert [item["id"] for item in repos_res.json()] == [repo.id]


def test_jwks_stale_cache_keeps_valid_module1_token_working_when_jwks_drops(client, settings, signing_key):
    from jwt import PyJWKClientError

    from github_sync.authentication import _LAST_KNOWN_SIGNING_KEYS

    _enable_auth(settings)
    settings.MODULE1_FALLBACK_ENABLED = True
    _LAST_KNOWN_SIGNING_KEYS.clear()
    owner = uuid4()
    bearer = _token(signing_key, owner)

    with patch("github_sync.authentication._jwks_client", return_value=_fake_jwks(signing_key)):
        first = client.get(reverse("repository-list"), HTTP_AUTHORIZATION=f"Bearer {bearer}")
    assert first.status_code == 200

    failing_jwks = SimpleNamespace(
        get_signing_key_from_jwt=lambda _tok: (_ for _ in ()).throw(PyJWKClientError("jwks unreachable"))
    )
    with patch("github_sync.authentication._jwks_client", return_value=failing_jwks):
        second = client.get(reverse("repository-list"), HTTP_AUTHORIZATION=f"Bearer {bearer}")
    assert second.status_code == 200
