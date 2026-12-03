from django.urls import path

from .views import analyze_commits, health, readiness, repository_insights, repository_insights_history

urlpatterns = [
    path("health", health, name="health"),
    path("health/readiness", readiness, name="readiness"),
    path("repositories/<int:pk>/insights", repository_insights, name="repository-insights"),
    path("repositories/<int:pk>/insights/history", repository_insights_history, name="repository-insights-history"),
    path("analyze", analyze_commits, name="analyze-commits"),
]
