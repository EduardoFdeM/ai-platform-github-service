from django.db import connection
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from .models import AnalysisSnapshot
from .permissions import Module1AccessPermission
from .serializers import (
    AnalysisSnapshotSerializer,
    AnalyzeRequestSerializer,
    ErrorSerializer,
    HealthSerializer,
    ReadinessSerializer,
    RepositoryIntelligenceSerializer,
)
from .services.health import readiness_report
from .services.intelligence import compute_repository_intelligence
from .services.sync_client import (
    RepositoryNotFoundError,
    SyncAuthError,
    SyncServiceUnavailableError,
    fetch_repository_and_commits,
)


def _error_response(code: str, detail: str, http_status: int) -> Response:
    return Response({"code": code, "detail": detail}, status=http_status)


def _persist_snapshot(result: dict, user_id=None) -> None:
    serializable_payload = {
        **result,
        "generated_at": result["generated_at"].isoformat(),
        "recent_commit_quality": [
            {**entry, "authored_at": entry["authored_at"].isoformat()}
            for entry in result.get("recent_commit_quality", [])
        ],
    }
    AnalysisSnapshot.objects.create(
        repository_id=result["repository"]["id"],
        repository_name=result["repository"]["name"],
        platform_user_id=user_id,
        period_days=result["period_days"],
        analysis_mode=result["analysis_mode"],
        total_commits=result["total_commits"],
        average_clarity_score=result["average_clarity_score"],
        payload=serializable_payload,
    )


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


@extend_schema(
    parameters=[
        OpenApiParameter(
            name="days",
            type=int,
            location=OpenApiParameter.QUERY,
            required=False,
            description="Janela de análise entre 1 e 365 dias (padrão: 30).",
        )
    ],
    responses={
        200: RepositoryIntelligenceSerializer,
        400: ErrorSerializer,
        404: ErrorSerializer,
        503: ErrorSerializer,
    },
)
@api_view(["GET"])
@permission_classes([Module1AccessPermission])
def repository_insights(request, pk):
    try:
        days = int(request.query_params.get("days", "30"))
    except ValueError:
        return _error_response("invalid_period", "days precisa ser um número inteiro.", status.HTTP_400_BAD_REQUEST)
    if not 1 <= days <= 365:
        return _error_response("invalid_period", "days precisa estar entre 1 e 365.", status.HTTP_400_BAD_REQUEST)

    try:
        repo_data, commits = fetch_repository_and_commits(pk, days=days, token=request.auth)
    except RepositoryNotFoundError:
        return _error_response("repository_not_found", "Repositório não encontrado.", status.HTTP_404_NOT_FOUND)
    except SyncAuthError as exc:
        return _error_response("sync_unauthorized", exc.detail, exc.status_code)
    except SyncServiceUnavailableError as exc:
        return _error_response("sync_service_unavailable", str(exc), status.HTTP_503_SERVICE_UNAVAILABLE)

    repo_name = repo_data.get("full_name") or f"{repo_data.get('owner', '')}/{repo_data.get('name', '')}".strip("/")
    result = compute_repository_intelligence(pk, repo_name or f"repo-{pk}", commits, days=days)
    user_id = getattr(request.user, "id", None) if getattr(request.user, "is_authenticated", False) else None
    _persist_snapshot(result, user_id=user_id)
    return Response(result)


@extend_schema(responses={200: AnalysisSnapshotSerializer(many=True)})
@api_view(["GET"])
@permission_classes([Module1AccessPermission])
def repository_insights_history(request, pk):
    queryset = AnalysisSnapshot.objects.filter(repository_id=pk).order_by("-created_at")
    if getattr(request.user, "is_authenticated", False) and not getattr(request.user, "is_fallback", False):
        queryset = queryset.filter(platform_user_id=request.user.id)
    return Response(AnalysisSnapshotSerializer(queryset[:20], many=True).data)


@extend_schema(request=AnalyzeRequestSerializer, responses={200: RepositoryIntelligenceSerializer})
@api_view(["POST"])
@permission_classes([Module1AccessPermission])
def analyze_commits(request):
    serializer = AnalyzeRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    result = compute_repository_intelligence(
        data["repository_id"],
        data["repository_name"],
        data["commits"],
        days=data["period_days"],
    )
    user_id = getattr(request.user, "id", None) if getattr(request.user, "is_authenticated", False) else None
    _persist_snapshot(result, user_id=user_id)
    return Response(result)
