import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

import jwt
import pytest
import requests
from cryptography.hazmat.primitives.asymmetric import rsa
from django.urls import reverse
from django.utils import timezone

from intelligence_api.models import AnalysisSnapshot
from intelligence_api.services.intelligence import compute_repository_intelligence, score_commit_message
from intelligence_api.services.sync_client import (
    RepositoryNotFoundError,
    SyncServiceUnavailableError,
    fetch_repository_and_commits,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _token(signing_key, subject, *, expires_in=1800):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(subject),
            "iss": "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io",
            "aud": "engenharia-software-api",
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "jti": str(uuid4()),
        },
        signing_key,
        algorithm="RS256",
        headers={"kid": "intel-key"},
    )


def test_commit_message_score_distinguishes_specific_and_vague_messages():
    clear = score_commit_message("feat(sync): reconciliar branches M2-131")
    vague = score_commit_message("ajustes")

    assert clear["score"] >= 75
    assert clear["label"] == "clara"
    assert vague["score"] < 50
    assert vague["label"] == "vaga"


def test_compute_intelligence_detects_bottlenecks_and_persists_nothing_by_itself():
    now = timezone.now()
    commits = [
        {"sha": str(i).zfill(40), "message": "ajustes", "author": "student", "authored_at": now - timedelta(hours=i)}
        for i in range(5)
    ]

    result = compute_repository_intelligence(1, "team/service", commits, days=30)

    assert result["total_commits"] == 5
    assert result["analysis_mode"] == "deterministic-v1"
    assert result["average_clarity_score"] < 60
    assert {"author_concentration", "commit_message_clarity"}.issubset(
        {item["code"] for item in result["bottlenecks"]}
    )


def test_insights_endpoint_fetches_commits_over_rest_and_persists_snapshot(client, settings, signing_key):
    settings.MODULE1_AUTH_REQUIRED = True
    owner = uuid4()
    bearer = _token(signing_key, owner)
    now = timezone.now().isoformat()
    sample_commits = [
        {"sha": "a" * 40, "message": "feat(api): expose commits endpoint M2-10", "author": "dev1", "authored_at": now}
    ]
    jwks = SimpleNamespace(get_signing_key_from_jwt=lambda _tok: SimpleNamespace(key=signing_key.public_key()))

    with (
        patch("intelligence_api.authentication._jwks_client", return_value=jwks),
        patch(
            "intelligence_api.views.fetch_repository_and_commits",
            return_value=({"id": 7, "full_name": "team/service"}, sample_commits),
        ),
    ):
        invalid = client.get(
            reverse("repository-insights", kwargs={"pk": 7}),
            {"days": "zero"},
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )
        valid = client.get(
            reverse("repository-insights", kwargs={"pk": 7}),
            {"days": 7},
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )
        history = client.get(
            reverse("repository-insights-history", kwargs={"pk": 7}),
            HTTP_AUTHORIZATION=f"Bearer {bearer}",
        )

    assert invalid.status_code == 400
    assert valid.status_code == 200
    assert valid.json()["repository"]["name"] == "team/service"
    assert valid.json()["period_days"] == 7
    assert AnalysisSnapshot.objects.filter(repository_id=7, platform_user_id=owner).count() == 1
    assert history.status_code == 200
    assert len(history.json()) == 1


def test_insights_endpoint_enforces_auth_and_maps_sync_errors(client, settings):
    settings.MODULE1_AUTH_REQUIRED = True
    unauth = client.get(reverse("repository-insights", kwargs={"pk": 1}))
    assert unauth.status_code == 401

    settings.MODULE1_FALLBACK_ENABLED = True
    settings.FALLBACK_SIGNING_SECRET = "shared-secret"
    now = datetime.now(UTC)
    key = hashlib.sha256(b"m2-fallback:shared-secret").hexdigest()
    fb_token = jwt.encode(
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

    with patch("intelligence_api.views.fetch_repository_and_commits", side_effect=RepositoryNotFoundError()):
        not_found = client.get(
            reverse("repository-insights", kwargs={"pk": 999}),
            HTTP_AUTHORIZATION=f"Bearer {fb_token}",
        )
    with patch("intelligence_api.views.fetch_repository_and_commits", side_effect=SyncServiceUnavailableError("down")):
        unavailable = client.get(
            reverse("repository-insights", kwargs={"pk": 999}),
            HTTP_AUTHORIZATION=f"Bearer {fb_token}",
        )

    assert not_found.status_code == 404
    assert unavailable.status_code == 503


def test_sync_client_paginates_and_handles_failures(settings):
    settings.SYNC_SERVICE_URL = "http://sync-service:8002"
    settings.SYNC_SERVICE_TIMEOUT = 2

    repo_resp = Mock(status_code=200, json=lambda: {"id": 3, "full_name": "team/repo"})
    page1 = Mock(status_code=200, json=lambda: {"results": [{"sha": "1"}], "next": "http://sync/page=2"})
    page2 = Mock(status_code=200, json=lambda: {"results": [{"sha": "2"}], "next": None})

    with patch("intelligence_api.services.sync_client.requests.get", side_effect=[repo_resp, page1, page2]):
        repo, commits = fetch_repository_and_commits(3, days=30, token="tok")

    assert repo["full_name"] == "team/repo"
    assert [c["sha"] for c in commits] == ["1", "2"]

    with patch("intelligence_api.services.sync_client.requests.get", side_effect=requests.Timeout("slow")):
        with pytest.raises(SyncServiceUnavailableError):
            fetch_repository_and_commits(3, days=30, token="tok")


def test_optional_provider_accepts_fenced_json_and_analyze_endpoint(client, settings):
    settings.MODULE1_AUTH_REQUIRED = False
    settings.AI_INSIGHTS_ENABLED = True
    settings.AI_PROVIDER_URL = "https://ai.example/v1/chat/completions"
    settings.AI_PROVIDER_API_KEY = "provider-secret"
    settings.AI_PROVIDER_MODEL = "gemini-compatible"
    response = Mock()
    response.json.return_value = {
        "choices": [
            {"message": {"content": "```json\n{\"recommendations\":[\"Revise a distribuicao de revisoes.\"]}\n```"}}
        ]
    }
    response.raise_for_status = Mock()

    with patch("intelligence_api.services.intelligence.requests.post", return_value=response) as post:
        res = client.post(
            reverse("analyze-commits"),
            {
                "repository_id": 5,
                "repository_name": "team/repo",
                "period_days": 30,
                "commits": [
                    {
                        "sha": "c" * 40,
                        "message": "feat(core): add endpoint",
                        "author": "dev",
                        "authored_at": timezone.now().isoformat(),
                    }
                ],
            },
            content_type="application/json",
        )

    assert res.status_code == 200
    assert res.json()["analysis_mode"] == "provider:gemini-compatible"
    assert "provider-secret" not in str(post.call_args.kwargs["json"])
    assert "recent_commit_quality" not in str(post.call_args.kwargs["json"])


def test_health_readiness_and_cors(client, db, settings):
    settings.CORS_ALLOWED_ORIGINS = ["https://front.example"]
    assert client.get(reverse("health")).status_code == 200
    assert client.get(reverse("readiness")).status_code == 200
    opt = client.options(reverse("health"), HTTP_ORIGIN="https://front.example")
    assert opt.status_code == 204
    assert opt.headers["Access-Control-Allow-Origin"] == "https://front.example"
