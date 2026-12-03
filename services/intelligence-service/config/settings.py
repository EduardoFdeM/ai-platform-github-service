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
    "intelligence_api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "intelligence_api.observability.CorrelationIdMiddleware",
    "intelligence_api.cors.CorsMiddleware",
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
            "NAME": os.getenv("POSTGRES_DB", "m2_intelligence"),
            "USER": os.getenv("POSTGRES_USER", "github_sync"),
            "PASSWORD": os.getenv("POSTGRES_PASSWORD", "github_sync"),
            "HOST": os.environ["POSTGRES_HOST"],
            "PORT": os.getenv("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": _sqlite_path("intelligence.sqlite3")}}

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ("intelligence_api.authentication.Module1JWTAuthentication",),
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "intelligence_api.exceptions.api_exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Módulo 2 · Intelligence & IA Microservice",
    "DESCRIPTION": "Microsserviço de análise de clareza, detecção de gargalos e recomendações com IA.",
    "VERSION": "1.0.0",
    "SERVE_AUTHENTICATION": (),
}

SYNC_SERVICE_URL = os.getenv("SYNC_SERVICE_URL", "http://localhost:8002").strip().rstrip("/")
SYNC_SERVICE_TIMEOUT = int(os.getenv("SYNC_SERVICE_TIMEOUT", "5"))

MODULE1_AUTH_REQUIRED = os.getenv("MODULE1_AUTH_REQUIRED", "true").lower() == "true"
MODULE1_JWT_ISSUER = os.getenv(
    "MODULE1_JWT_ISSUER", "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io"
).rstrip("/")
MODULE1_JWT_AUDIENCE = os.getenv("MODULE1_JWT_AUDIENCE", "engenharia-software-api")
MODULE1_JWKS_URL = os.getenv(
    "MODULE1_JWKS_URL",
    "https://mod1-auth.whitemeadow-deba1090.brazilsouth.azurecontainerapps.io/.well-known/jwks.json",
)
MODULE1_JWKS_TIMEOUT = int(os.getenv("MODULE1_JWKS_TIMEOUT", "15"))
MODULE1_JWKS_CACHE_SECONDS = int(os.getenv("MODULE1_JWKS_CACHE_SECONDS", "300"))
MODULE1_FALLBACK_ENABLED = os.getenv("MODULE1_FALLBACK_ENABLED", "true").lower() == "true"

AI_INSIGHTS_ENABLED = os.getenv("AI_INSIGHTS_ENABLED", "false").lower() == "true"
AI_PROVIDER_URL = os.getenv("AI_PROVIDER_URL", "")
AI_PROVIDER_API_KEY = os.getenv("AI_PROVIDER_API_KEY", "")
AI_PROVIDER_MODEL = os.getenv("AI_PROVIDER_MODEL", "configured-model")
AI_PROVIDER_TIMEOUT = int(os.getenv("AI_PROVIDER_TIMEOUT", "15"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "intelligence_api.observability.JsonFormatter"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}
