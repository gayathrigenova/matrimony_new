import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    if not path.is_file():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        os.environ.setdefault(key, value)


_load_env_file(BASE_DIR / ".env.local")
_load_env_file(BASE_DIR / ".env")


# =========================================================
# SECURITY
# =========================================================

SECRET_KEY = os.getenv(
    "DJANGO_SECRET_KEY",
    "django-insecure-local-development-only"
)

DEBUG = os.getenv("DEBUG", "False").lower() == "true"

ALLOWED_HOSTS = [
    host.strip() for host in os.getenv(
        "DJANGO_ALLOWED_HOSTS",
        "matrimonynew-production.up.railway.app,localhost,127.0.0.1,keralakkaramatrimony.com,www.keralakkaramatrimony.com",
    ).split(",") if host.strip()
]

FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    "https://keralakkaramatrimony.com",
).strip().rstrip("/")


# =========================================================
# APPLICATIONS
# =========================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",

    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",

    "accounts",
    "registrations",
    "profiles",
    "memberships",
    "enquiries",
    "adminpanel",
    "notifications",
    "anymail",
]


# =========================================================
# MIDDLEWARE
# =========================================================

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "config.seo.CanonicalDomainMiddleware",

    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"

WSGI_APPLICATION = "config.wsgi.application"


# =========================================================
# TEMPLATES
# =========================================================

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


# =========================================================
# DATABASE
# =========================================================

DB_HOST = os.getenv("DB_HOST") or os.getenv("MYSQLHOST")

if DB_HOST:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv(
                "DB_NAME",
                os.getenv("MYSQLDATABASE", "matrimony_db")
            ),
            "USER": os.getenv(
                "DB_USER",
                os.getenv("MYSQLUSER", "root")
            ),
            "PASSWORD": os.getenv(
                "DB_PASSWORD",
                os.getenv("MYSQLPASSWORD", "")
            ),
            "HOST": DB_HOST,
            "PORT": os.getenv(
                "DB_PORT",
                os.getenv("MYSQLPORT", "3306")
            ),
        }
    }

elif os.getenv("RAILWAY_ENVIRONMENT"):
    raise RuntimeError(
        "Set MYSQLHOST and the Railway MySQL credentials for deployment."
    )

else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# =========================================================
# CUSTOM USER
# =========================================================

AUTH_USER_MODEL = "accounts.User"


# =========================================================
# PASSWORD VALIDATION
# =========================================================

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "UserAttributeSimilarityValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "MinimumLengthValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "CommonPasswordValidator"
        ),
    },
    {
        "NAME": (
            "django.contrib.auth.password_validation."
            "NumericPasswordValidator"
        ),
    },
]


# =========================================================
# INTERNATIONALIZATION
# =========================================================

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True


# =========================================================
# STATIC
# =========================================================

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

try:
    import whitenoise  # noqa: F401
except ImportError:
    STATICFILES_BACKEND = (
        "django.contrib.staticfiles.storage.StaticFilesStorage"
    )
else:
    STATICFILES_BACKEND = (
        "whitenoise.storage.CompressedManifestStaticFilesStorage"
    )

STORAGES = {
    "default": {
        "BACKEND": "config.storage.PersistentMediaStorage"
    },
    "staticfiles": {
        "BACKEND": STATICFILES_BACKEND
    },
}


# =========================================================
# MEDIA
# =========================================================

MEDIA_URL = "/media/"
if os.getenv("RAILWAY_ENVIRONMENT"):
    # Railway's configured mount path is authoritative. The default lets the
    # service boot while a volume is being attached, but is not persistent.
    MEDIA_ROOT = Path(os.getenv("RAILWAY_VOLUME_MOUNT_PATH") or "/app/media")
else:
    MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT") or BASE_DIR / "media")


# =========================================================
# DRF
# =========================================================

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_THROTTLE_RATES": {
        "password_reset": "5/hour",
        "password_reset_confirm": "10/hour",
    },
}

# Keep access tokens short lived, while giving active admins enough time to
# work without repeated login interruptions. Refresh tokens remain finite.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": True,
}


# =========================================================
# CORS
# =========================================================

CORS_ALLOWED_ORIGINS = [
    origin.strip().rstrip("/") for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        f"http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,{FRONTEND_URL}",
    ).split(",") if origin.strip()
]
if "http://localhost:5174" not in CORS_ALLOWED_ORIGINS:
    CORS_ALLOWED_ORIGINS.append("http://localhost:5174")

CORS_ALLOW_CREDENTIALS = True

CORS_ALLOW_METHODS = [
    "DELETE",
    "GET",
    "OPTIONS",
    "PATCH",
    "POST",
    "PUT",
]

CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "user-agent",
    "x-csrftoken",
    "x-requested-with",
]


# =========================================================
# CSRF
# =========================================================

CSRF_TRUSTED_ORIGINS = [
    origin.strip().rstrip("/") for origin in os.getenv(
        "CSRF_TRUSTED_ORIGINS",
        f"http://localhost:5173,http://127.0.0.1:5173,https://matrimonynew-production.up.railway.app,{FRONTEND_URL},https://www.keralakkaramatrimony.com",
    ).split(",") if origin.strip()
]

# =========================================================
# RAILWAY HTTPS
# =========================================================

SECURE_PROXY_SSL_HEADER = (
    "HTTP_X_FORWARDED_PROTO",
    "https",
)

IS_RAILWAY = bool(os.getenv("RAILWAY_ENVIRONMENT"))

if IS_RAILWAY:
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True


# =========================================================
# EMAIL
# =========================================================

EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "10"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv(
    "EMAIL_USE_TLS",
    "false" if EMAIL_PORT == 465 else "true",
).lower() == "true"
EMAIL_USE_SSL = os.getenv(
    "EMAIL_USE_SSL",
    "true" if EMAIL_PORT == 465 else "false",
).lower() == "true"
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured(
        "EMAIL_USE_TLS and EMAIL_USE_SSL cannot both be enabled."
    )
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER).strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
if RESEND_API_KEY:
    EMAIL_BACKEND = "anymail.backends.resend.EmailBackend"
    ANYMAIL = {"RESEND_API_KEY": RESEND_API_KEY}
else:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

OTP_EXPIRY_SECONDS = int(os.getenv("OTP_EXPIRY_SECONDS", "600"))
OTP_RESEND_COOLDOWN_SECONDS = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
REGISTRATION_COMPLETION_TOKEN_SECONDS = int(
    os.getenv("REGISTRATION_COMPLETION_TOKEN_SECONDS", "1800")
)
if min(
    OTP_EXPIRY_SECONDS,
    OTP_RESEND_COOLDOWN_SECONDS,
    OTP_MAX_ATTEMPTS,
    REGISTRATION_COMPLETION_TOKEN_SECONDS,
) <= 0:
    raise ImproperlyConfigured(
        "OTP expiry, resend cooldown, attempt limit, and registration completion "
        "token lifetime must be positive integers."
    )

SMS_PROVIDER = os.getenv("SMS_PROVIDER", "").strip().lower()
if SMS_PROVIDER not in {"", "disabled", "twilio", "http"}:
    raise ImproperlyConfigured(
        "SMS_PROVIDER must be 'twilio', 'http', or 'disabled'."
    )
SMS_API_URL = os.getenv("SMS_API_URL", "").strip()
SMS_API_KEY = os.getenv("SMS_API_KEY", "")
SMS_API_KEY_HEADER = os.getenv("SMS_API_KEY_HEADER", "Authorization").strip()
SMS_API_KEY_PREFIX = os.getenv("SMS_API_KEY_PREFIX", "Bearer").strip()
SMS_SENDER_ID = os.getenv("SMS_SENDER_ID", "").strip()
SMS_TIMEOUT = int(os.getenv("SMS_TIMEOUT", "10"))
SMS_DEFAULT_COUNTRY_CODE = os.getenv("SMS_DEFAULT_COUNTRY_CODE", "+91").strip()
# Genova Technologies registration OTP configuration. Credentials remain
# backend-only and are read exclusively from Railway environment variables.
GENOVA_SMS_API_URL = "https://sms.genovatechnologies.com/api/sms/v1.0/send-sms"
GENOVA_SMS_ACCESS_TOKEN = os.getenv("SMS_ACCESS_TOKEN", "").strip()
GENOVA_SMS_ACCESS_TOKEN_KEY = os.getenv("SMS_ACCESS_TOKEN_KEY", "").strip()
GENOVA_SMS_ROUTE = "transactional"
GENOVA_SMS_HEADER = "KRLMTY"
GENOVA_SMS_ENTITY_ID = "1701173856253719483"
GENOVA_OTP_TEMPLATE_ID = "1777179500154552461"
GENOVA_NEW_INTEREST_TEMPLATE_ID = "1777179500781294749"
GENOVA_GOLD_PAYMENT_TEMPLATE_ID = "1777179500817205234"
GENOVA_DIAMOND_PAYMENT_TEMPLATE_ID = "1777179506547905980"
GENOVA_GOLD_ACTIVATION_TEMPLATE_ID = "1777179506713808487"
GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID = os.getenv(
    "GENOVA_PLAN_EXPIRY_BEFORE_TEMPLATE_ID", ""
).strip()
GENOVA_PLAN_EXPIRED_TEMPLATE_ID = os.getenv(
    "GENOVA_PLAN_EXPIRED_TEMPLATE_ID", ""
).strip()
GENOVA_SMS_CONTENT_TYPE = "text"
GENOVA_SMS_WEBHOOK_ID = os.getenv("GENOVA_SMS_WEBHOOK_ID", "").strip()
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "").strip()

MOBILE_OTP_MODE = os.getenv(
    "MOBILE_OTP_MODE",
    "console" if DEBUG else "disabled",
).strip().lower()
if MOBILE_OTP_MODE not in {"console", "disabled"}:
    raise ImproperlyConfigured(
        "MOBILE_OTP_MODE must be either 'console' or 'disabled'."
    )

RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "").strip()
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
