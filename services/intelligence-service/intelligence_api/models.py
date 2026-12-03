from django.db import models


class AnalysisSnapshot(models.Model):
    repository_id = models.PositiveBigIntegerField(db_index=True)
    repository_name = models.CharField(max_length=255)
    platform_user_id = models.UUIDField(null=True, blank=True, db_index=True)
    period_days = models.PositiveIntegerField(default=30)
    analysis_mode = models.CharField(max_length=120)
    total_commits = models.PositiveIntegerField(default=0)
    average_clarity_score = models.FloatField(null=True, blank=True)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        indexes = [models.Index(fields=("repository_id", "-created_at"))]

    def __str__(self):
        return f"{self.repository_name} ({self.period_days}d · {self.analysis_mode})"
