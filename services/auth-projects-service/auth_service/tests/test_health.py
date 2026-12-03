from unittest.mock import Mock, patch

import requests
from django.urls import reverse

from auth_service.services.health import readiness_report


def test_readiness_checks_db_and_schema(db):
    report = readiness_report()

    assert report["status"] == "ready"
    assert report["checks"]["database"]["status"] == "up"
    assert report["checks"]["schema"]["status"] == "up"


def test_health_endpoint_returns_healthy(client, db):
    response = client.get(reverse("health"))

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_modules_health_aggregates_microservices_and_external_dependencies(client, settings, db):
    settings.MODULE1_FALLBACK_ENABLED = True
    settings.SYNC_SERVICE_URL = "http://sync-service:8002"
    settings.INTELLIGENCE_SERVICE_URL = "http://intelligence-service:8003"
    settings.MODULE6_NOTIFICATIONS_ENABLED = False
    settings.AI_INSIGHTS_ENABLED = False

    ok_response = Mock(status_code=200)
    with patch("auth_service.services.health.requests.get", return_value=ok_response):
        res_ok = client.get(reverse("modules-health"))

    assert res_ok.status_code == 200
    payload_ok = res_ok.json()
    assert payload_ok["overall_status"] == "operational"
    ids = {item["id"]: item["status"] for item in payload_ok["modules"]}
    assert ids["module2_auth_gateway"] == "up"
    assert ids["module2_sync"] == "up"
    assert ids["module2_intelligence"] == "up"
    assert ids["module1_auth"] == "up"

    def fail_sync(url, **_kwargs):
        if "sync-service" in url:
            raise requests.ConnectTimeout("timeout")
        return ok_response

    with patch("auth_service.services.health.requests.get", side_effect=fail_sync):
        res_down = client.get(reverse("modules-health"))

    assert res_down.status_code == 200
    payload_down = res_down.json()
    assert payload_down["overall_status"] == "down"
    assert {item["id"]: item["status"] for item in payload_down["modules"]}["module2_sync"] == "down"


def test_readiness_endpoint_and_degraded_external_probes(client, settings, db):
    settings.MODULE1_FALLBACK_ENABLED = True
    settings.MODULE6_NOTIFICATIONS_ENABLED = True
    settings.MODULE6_INTEGRATION_KEY = "k"
    settings.AI_INSIGHTS_ENABLED = True
    settings.AI_PROVIDER_URL = "https://ai.example"
    settings.SYNC_SERVICE_URL = ""
    settings.INTELLIGENCE_SERVICE_URL = ""

    ready = client.get(reverse("readiness"))
    assert ready.status_code == 200

    rate_limited = Mock(status_code=429, headers={"X-RateLimit-Remaining": "0"})
    with patch("auth_service.services.health.requests.get", return_value=rate_limited):
        res = client.get(reverse("modules-health"))

    assert res.status_code == 200
    statuses = {item["id"]: item["status"] for item in res.json()["modules"]}
    assert statuses["github_api"] == "degraded"
    assert statuses["ai_insights"] == "configured"

