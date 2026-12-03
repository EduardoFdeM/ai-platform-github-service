from django.urls import path

from .views import (
    health,
    modules_health,
    platform_me,
    platform_project_detail,
    platform_projects,
    platform_register,
    platform_token,
    readiness,
)

urlpatterns = [
    path("health", health, name="health"),
    path("health/readiness", readiness, name="readiness"),
    path("health/modules", modules_health, name="modules-health"),
    path("platform/auth/register", platform_register, name="platform-register"),
    path("platform/auth/token", platform_token, name="platform-token"),
    path("platform/auth/me", platform_me, name="platform-me"),
    path("platform/projects", platform_projects, name="platform-projects"),
    path("platform/projects/<uuid:project_id>", platform_project_detail, name="platform-project-detail"),
]
