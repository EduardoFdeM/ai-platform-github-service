import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _sqlite_path(filename: str) -> Path:
    explicit = os.getenv("SQLITE_PATH", "").strip()
    if explicit:
        return Path(explicit)
    if os.getenv("WEBSITE_SITE_NAME") and Path("/home").is_dir():
        data_dir = Path("/home/data")
        data_dir.mkdir(parents=True, exist_ok=True)
        return data_dir / filename
    return BASE_DIR / filename


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "unsafe-development-key")
FALLBACK_SIGNING_SECRET = os.getenv("FALLBACK_SIGNING_SECRET", "").strip() or SECRET_KEY
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
ALLOWED_HOSTS = [host for host in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if host]
CSRF_TRUSTED_ORIGINS = [origin for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if origin]
CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = os.getenv("SECURE_SSL_REDIRECT", "false").lower() == "true"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "auth_service",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "auth_service.observability.CorrelationIdMiddleware",
    "auth_service.cors.CorsMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": ["django.template.context_processors.request"]},
    }
]

if os.getenv("POSTGRES_HOST"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("POSTGRES_DB", "m2_auth"),
            "USER": os.getenv("POSTGRES_USER", "github_sync"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "github_sync"),
            "HOST": os.environ["POSTGRES_HOST"],
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": _sqlite_path("auth.sqlite3")}}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("auth_service.authentication.Module1JWTAuthentication",),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "auth_service.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_RATES": {"platform_auth": os.getenv("PLATFORM_AUTH_THROTTLE_RATE", "20/minute")},
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Módulo 2 · Auth & Projects Microservice",
    "DESCRIPTION": "Microsserviço de identidade federada (M1), contingência local e saúde agregada.",
    "VERSION": "1.0.0",
    "SERVE_AUTHENTICATION": (),
}

MODULE1_AUTH_REQUIRED = os.getenv("MODULE1_AUTH_REQUIRED", "true").lower() == "true"
MODULE1_AUTH_BASE_URL = os.getenv(
    "MODULE1_AUTH_BASE_URL", "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io"
).rstrip("/")
MODULE1_PROJECTS_BASE_URL = os.getenv(
    "MODULE1_PROJECTS_BASE_URL", "https://mod1-projects.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io"
).rstrip("/")
MODULE1_JWT_ISSUER = os.getenv(
    "MODULE1_JWT_ISSUER", "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io"
).rstrip("/")
MODULE1_JWT_AUDIENCE = os.getenv("MODULE1_JWT_AUDIENCE", "engenharia-software-api")
MODULE1_JWKS_URL = os.getenv(
    "MODULE1_JWKS_URL",
    "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io/.well-known/jwks.json",
)
MODULE1_HTTP_CONNECT_TIMEOUT = int(os.getenv("MODULE1_HTTP_CONNECT_TIMEOUT", "5"))
MODULE1_HTTP_READ_TIMEOUT = int(os.getenv("MODULE1_HTTP_READ_TIMEOUT", "45"))
MODULE1_HTTP_TIMEOUT = (MODULE1_HTTP_CONNECT_TIMEOUT, MODULE1_HTTP_READ_TIMEOUT)
MODULE1_JWKS_TIMEOUT = int(os.getenv("MODULE1_JWKS_TIMEOUT", "15"))
MODULE1_JWKS_CACHE_SECONDS = int(os.getenv("MODULE1_JWKS_CACHE_SECONDS", "300"))
MODULE1_FALLBACK_ENABLED = os.getenv("MODULE1_FALLBACK_ENABLED", "true").lower() == "true"
MODULE1_FALLBACK_TTL_SECONDS = int(os.getenv("MODULE1_FALLBACK_TTL_SECONDS", "3600"))
MODULE1_HEALTH_TIMEOUT = int(os.getenv("MODULE1_HEALTH_TIMEOUT", "3"))

SYNC_SERVICE_URL = os.getenv("SYNC_SERVICE_URL", "").strip().rstrip("/")
INTELLIGENCE_SERVICE_URL = os.getenv("INTELLIGENCE_SERVICE_URL", "").strip().rstrip("/")

GITHUB_API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com")
GITHUB_DEFAULT_TOKEN = os.getenv("GITHUB_DEFAULT_TOKEN", "").strip()
GITHUB_CA_BUNDLE = os.getenv("GITHUB_CA_BUNDLE") or True
MODULE6_NOTIFICATIONS_ENABLED = os.getenv("MODULE6_NOTIFICATIONS_ENABLED", "false").lower() == "true"
MODULE6_NOTIFICATIONS_URL = os.getenv(
    "MODULE6_NOTIFICATIONS_URL",
    "https://software6-bff-2-cnbqhhgdcndzgwdx.chilecentral-01.azurewebsites.net/api/integrations/notifications",
)
MODULE6_INTEGRATION_KEY = os.getenv("MODULE6_INTEGRATION_KEY", "")
AI_INSIGHTS_ENABLED = os.getenv("AI_INSIGHTS_ENABLED", "false").lower() == "true"
AI_PROVIDER_URL = os.getenv("AI_PROVIDER_URL", "")
AI_PROVIDER_MODEL = os.getenv("AI_PROVIDER_MODEL", "configured-model")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "auth_service.observability.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}
