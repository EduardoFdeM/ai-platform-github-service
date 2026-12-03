from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="AnalysisSnapshot",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("repository_id", models.PositiveBigIntegerField(db_index=True)),
                ("repository_name", models.CharField(max_length=255)),
                ("platform_user_id", models.UUIDField(blank=True, db_index=True, null=True)),
                ("period_days", models.PositiveIntegerField(default=30)),
                ("analysis_mode", models.CharField(max_length=120)),
                ("total_commits", models.PositiveIntegerField(default=0)),
                ("average_clarity_score", models.FloatField(blank=True, null=True)),
                ("payload", models.JSONField(default=dict)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
            ],
            options={
                "indexes": [models.Index(fields=["repository_id", "-created_at"], name="intelligenc_reposit_2fb418_idx")],
            },
        ),
    ]
