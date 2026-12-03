from django.db import models


class AuthAuditLog(models.Model):
    event_type = models.CharField(max_length=40, db_index=True)
    auth_mode = models.CharField(max_length=20)
    subject = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return f"{self.event_type}:{self.auth_mode}"
