from rest_framework import serializers


class PlatformRegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=320)
    display_name = serializers.CharField(min_length=1, max_length=120)
    password = serializers.CharField(min_length=12, max_length=128, write_only=True)


class PlatformTokenRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=320)
    password = serializers.CharField(max_length=128, write_only=True)


class PlatformTokenResponseSerializer(serializers.Serializer):
    access_token = serializers.CharField()
    token_type = serializers.CharField()
    expires_in = serializers.IntegerField(min_value=1)
    auth_mode = serializers.ChoiceField(choices=("module1", "fallback"), required=False)


class PlatformProjectDraftSerializer(serializers.Serializer):
    name = serializers.CharField(min_length=1, max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField()
    detail = serializers.CharField()


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField(help_text="healthy ou unhealthy")
    database = serializers.CharField(help_text="up ou down")


class ReadinessSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=("ready", "not_ready"))
    checks = serializers.DictField(child=serializers.DictField())


class ModuleHealthItemSerializer(serializers.Serializer):
    id = serializers.CharField()
    name = serializers.CharField()
    role = serializers.ChoiceField(choices=("core", "dependency_with_fallback", "external", "optional_isolated"))
    status = serializers.ChoiceField(choices=("up", "down", "degraded", "configured", "not_configured"))
    latency_ms = serializers.FloatField(allow_null=True)
    detail = serializers.CharField()


class ModulesHealthSerializer(serializers.Serializer):
    checked_at = serializers.DateTimeField()
    overall_status = serializers.ChoiceField(choices=("operational", "degraded", "down"))
    fallback_enabled = serializers.BooleanField()
    modules = ModuleHealthItemSerializer(many=True)
