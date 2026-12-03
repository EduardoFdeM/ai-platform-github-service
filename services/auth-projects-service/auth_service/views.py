import logging

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import AuthAuditLog
from .serializers import (
    ErrorSerializer,
    HealthSerializer,
    ModulesHealthSerializer,
    PlatformProjectDraftSerializer,
    PlatformRegistrationSerializer,
    PlatformTokenRequestSerializer,
    PlatformTokenResponseSerializer,
    ReadinessSerializer,
)
from .services.fallback_auth import (
    create_fallback_project,
    fallback_projects_for_user,
    fallback_user_from_claims,
    is_module1_unavailable,
    issue_fallback_token,
)
from .services.health import modules_health_report, readiness_report
from .services.platform import (
    PlatformServiceError,
    create_project,
    current_user,
    delete_project,
    issue_token,
    list_projects,
    register_user,
)
from .services.sync_client import SyncServiceError, has_linked_repositories
from .throttles import PlatformAuthThrottle

logger = logging.getLogger(__name__)


def _error_response(code: str, detail: str, http_status: int) -> Response:
    return Response({"code": code, "detail": detail}, status=http_status)


def _platform_error_response(exc: PlatformServiceError) -> Response:
    payload = exc.detail if isinstance(exc.detail, dict) else {"detail": str(exc.detail)}
    return Response(payload, status=exc.status_code)


@extend_schema(responses={200: HealthSerializer, 503: HealthSerializer}, auth=[])
@api_view(["GET"])
def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return Response({"status": "unhealthy", "database": "down"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"status": "healthy", "database": "up"})


@extend_schema(responses={200: ReadinessSerializer, 503: ReadinessSerializer}, auth=[])
@api_view(["GET"])
def readiness(request):
    report = readiness_report()
    response_status = status.HTTP_200_OK if report["status"] == "ready" else status.HTTP_503_SERVICE_UNAVAILABLE
    return Response(report, status=response_status)


@extend_schema(responses={200: ModulesHealthSerializer}, auth=[])
@api_view(["GET"])
def modules_health(request):
    return Response(modules_health_report())


@extend_schema(request=PlatformRegistrationSerializer, responses={200: dict, 422: dict, 503: ErrorSerializer}, auth=[])
@api_view(["POST"])
@throttle_classes([PlatformAuthThrottle])
def platform_register(request):
    serializer = PlatformRegistrationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        result = register_user(serializer.validated_data)
        AuthAuditLog.objects.create(event_type="register", auth_mode="module1")
        return Response(result)
    except PlatformServiceError as exc:
        if is_module1_unavailable(exc):
            logger.warning("module1_register_fallback_used")
            AuthAuditLog.objects.create(event_type="register", auth_mode="fallback")
            return Response({"message": "Conta preparada em modo contingência local.", "auth_mode": "fallback"})
        return _platform_error_response(exc)


@extend_schema(
    request=PlatformTokenRequestSerializer,
    responses={200: PlatformTokenResponseSerializer, 401: ErrorSerializer, 422: dict, 503: ErrorSerializer},
    auth=[],
)
@api_view(["POST"])
@throttle_classes([PlatformAuthThrottle])
def platform_token(request):
    serializer = PlatformTokenRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        payload = issue_token(serializer.validated_data["email"], serializer.validated_data["password"])
        AuthAuditLog.objects.create(event_type="token", auth_mode="module1")
        return Response({**payload, "auth_mode": "module1"})
    except PlatformServiceError as exc:
        if is_module1_unavailable(exc):
            logger.warning("module1_auth_fallback_issued")
            AuthAuditLog.objects.create(event_type="token", auth_mode="fallback")
            return Response(issue_fallback_token(serializer.validated_data["email"]))
        return _platform_error_response(exc)


@extend_schema(responses={200: dict, 401: ErrorSerializer, 503: ErrorSerializer})
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def platform_me(request):
    if getattr(request.user, "is_fallback", False):
        return Response(fallback_user_from_claims(request.user.id, request.user.claims))
    try:
        return Response({**current_user(request.auth), "auth_mode": "module1"})
    except PlatformServiceError as exc:
        if is_module1_unavailable(exc):
            logger.warning("module1_me_fallback_used")
            return Response(fallback_user_from_claims(request.user.id, request.user.claims))
        return _platform_error_response(exc)


@extend_schema(
    request=PlatformProjectDraftSerializer,
    responses={200: dict, 201: dict, 401: ErrorSerializer, 503: ErrorSerializer},
)
@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def platform_projects(request):
    if getattr(request.user, "is_fallback", False):
        if request.method == "GET":
            return Response(fallback_projects_for_user(request.auth, request.user.id))
        serializer = PlatformProjectDraftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            create_fallback_project(request.user.id, serializer.validated_data),
            status=status.HTTP_201_CREATED,
        )

    try:
        if request.method == "GET":
            return Response(list_projects(request.auth))
        serializer = PlatformProjectDraftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(create_project(request.auth, serializer.validated_data), status=status.HTTP_201_CREATED)
    except PlatformServiceError as exc:
        if is_module1_unavailable(exc):
            logger.warning("module1_projects_fallback_used", extra={"method": request.method})
            if request.method == "GET":
                return Response(fallback_projects_for_user(request.auth, request.user.id))
            serializer = PlatformProjectDraftSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            return Response(
                create_fallback_project(request.user.id, serializer.validated_data),
                status=status.HTTP_201_CREATED,
            )
        return _platform_error_response(exc)


@extend_schema(
    responses={
        204: None,
        401: ErrorSerializer,
        403: ErrorSerializer,
        404: ErrorSerializer,
        409: ErrorSerializer,
        503: ErrorSerializer,
    },
)
@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
def platform_project_detail(request, project_id):
    try:
        if has_linked_repositories(request.auth, project_id):
            return _error_response(
                "project_has_github_links",
                "Desvincule os repositórios do GitHub Sync antes de excluir este projeto.",
                status.HTTP_409_CONFLICT,
            )
    except SyncServiceError:
        return _error_response(
            "sync_service_unavailable",
            "Não foi possível confirmar se há repositórios vinculados neste projeto.",
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    if getattr(request.user, "is_fallback", False):
        return Response(status=status.HTTP_204_NO_CONTENT)
    try:
        delete_project(request.auth, project_id)
        return Response(status=status.HTTP_204_NO_CONTENT)
    except PlatformServiceError as exc:
        if is_module1_unavailable(exc):
            logger.warning("module1_project_delete_fallback_used")
            return Response(status=status.HTTP_204_NO_CONTENT)
        return _platform_error_response(exc)
