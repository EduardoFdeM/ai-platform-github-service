from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """Minimal dependency-free CORS handler for cross-origin SPA calls."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin", "").rstrip("/")
        allowed = getattr(settings, "CORS_ALLOWED_ORIGINS", [])
        allow_origin = "*" if "*" in allowed else (origin if origin and origin in allowed else "")

        if request.method == "OPTIONS" and allow_origin:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)

        if allow_origin:
            response["Access-Control-Allow-Origin"] = allow_origin
            response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-Request-ID"
            response["Access-Control-Expose-Headers"] = "X-Request-ID"
            if allow_origin != "*":
                response["Vary"] = "Origin"
        return response
