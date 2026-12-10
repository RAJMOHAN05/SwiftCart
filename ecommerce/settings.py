from pathlib import Path
import os
import sys

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# Load KEY=value pairs from .env for local runs; real environment variables win.
_env_file = BASE_DIR / ".env"
if _env_file.exists() and "test" not in sys.argv:
    for _line in _env_file.read_text().splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _key, _value = _line.split("=", 1)
            os.environ.setdefault(_key.strip(), _value.strip().strip("\"'"))

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "django-insecure-local-development-key")
DEBUG = os.getenv("DJANGO_DEBUG", "True").lower() == "true"
ALLOWED_HOSTS = [
    item.strip()
    for item in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if item.strip()
]
# Render provides the site's public hostname and URL.
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "store",
    "cart",
    "orders",
    "accounts",
    "support",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "ecommerce.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cart.context_processors.cart",
                "store.context_processors.store_navigation",
                "accounts.context_processors.social_login",
            ],
        },
    },
]

WSGI_APPLICATION = "ecommerce.wsgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if DATABASE_URL:
    DATABASES = {
        "default": dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=60,
            conn_health_checks=True,
            ssl_require="supabase" in DATABASE_URL,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
if DEBUG or "test" in sys.argv:
    STATICFILES_BACKEND = "django.contrib.staticfiles.storage.StaticFilesStorage"
else:
    STATICFILES_BACKEND = "whitenoise.storage.CompressedManifestStaticFilesStorage"
STORAGES = {"staticfiles": {"BACKEND": STATICFILES_BACKEND}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "store:home"
LOGIN_URL = "login"

AUTHENTICATION_BACKENDS = [
    # Email or mobile number + password (old usernames still work too).
    "accounts.backends.EmailOrPhoneBackend",
    "allauth.account.auth_backends.AuthenticationBackend",
]

# Google login is enabled only when both OAuth credentials are provided.
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET", "")
GOOGLE_LOGIN_ENABLED = bool(GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET)
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "SCOPE": ["profile", "email"],
        "AUTH_PARAMS": {"prompt": "select_account"},
        **(
            {"APP": {"client_id": GOOGLE_CLIENT_ID, "secret": GOOGLE_CLIENT_SECRET}}
            if GOOGLE_LOGIN_ENABLED
            else {}
        ),
    }
}
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_REQUIRED = True
# Google verifies the email, so a Google login with the email of an existing
# SwiftCart account logs into that account instead of asking to sign up again.
SOCIALACCOUNT_EMAIL_AUTHENTICATION = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION_AUTO_CONNECT = True
SOCIALACCOUNT_ADAPTER = "accounts.adapters.SocialAccountAdapter"
ACCOUNT_EMAIL_VERIFICATION = "none"

# Mobile number login with a one-time SMS code.
# Firebase Phone Auth sends the SMS; its web config values are public (they ship to the
# browser), the security comes from Firebase's authorized domains and reCAPTCHA.
FIREBASE_API_KEY = os.getenv("FIREBASE_API_KEY", "")
FIREBASE_AUTH_DOMAIN = os.getenv("FIREBASE_AUTH_DOMAIN", "")
FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "")
FIREBASE_JS_VERSION = os.getenv("FIREBASE_JS_VERSION", "13.5.0")
_firebase_ready = bool(FIREBASE_API_KEY and FIREBASE_AUTH_DOMAIN and FIREBASE_PROJECT_ID)
# textbee.dev (free): sends the OTP as a normal SMS from your own Android phone.
TEXTBEE_API_KEY = os.getenv("TEXTBEE_API_KEY", "")
TEXTBEE_DEVICE_ID = os.getenv("TEXTBEE_DEVICE_ID", "")
# Caps that protect the free SMS quota (textbee free plan: 50/day, 300/month).
PHONE_OTP_DAILY_LIMIT = int(os.getenv("PHONE_OTP_DAILY_LIMIT", "45"))
PHONE_OTP_MAX_PER_IP_HOUR = int(os.getenv("PHONE_OTP_MAX_PER_IP_HOUR", "10"))
# "textbee", "firebase", "console" (code printed in the terminal, local testing only) or "off".
# An empty value (e.g. "PHONE_OTP_PROVIDER=" in .env) means automatic.
PHONE_OTP_PROVIDER = os.getenv("PHONE_OTP_PROVIDER", "").strip().lower() or (
    "textbee" if TEXTBEE_API_KEY
    else "firebase" if _firebase_ready
    else ("console" if DEBUG else "off")
)
if PHONE_OTP_PROVIDER == "console" and not DEBUG and "test" not in sys.argv:
    PHONE_OTP_PROVIDER = "off"  # never print login codes on the live site
if PHONE_OTP_PROVIDER == "firebase" and not _firebase_ready:
    PHONE_OTP_PROVIDER = "off"
if PHONE_OTP_PROVIDER == "textbee" and not TEXTBEE_API_KEY:
    PHONE_OTP_PROVIDER = "off"
if PHONE_OTP_PROVIDER not in {"firebase", "console", "textbee"}:
    PHONE_OTP_PROVIDER = ""

# Password reset links stay valid for 2 hours.
PASSWORD_RESET_TIMEOUT = 2 * 60 * 60

CART_SESSION_ID = "cart"
CART_COUPON_ID = "coupon_id"

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = os.getenv("DJANGO_SECURE_SSL_REDIRECT", "False").lower() == "true"
SECURE_REDIRECT_EXEMPT = [r"^health/$"]
SECURE_HSTS_SECONDS = int(os.getenv("DJANGO_SECURE_HSTS_SECONDS", "0"))
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = SECURE_HSTS_SECONDS > 0
CSRF_TRUSTED_ORIGINS = [
    item.strip()
    for item in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",")
    if item.strip()
]

DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "SwiftCart <orders@swiftcart.local>")
EMAIL_BACKEND = os.getenv(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.gmail.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() == "true"
# Emails are sent during the request, so an unreachable SMTP server must not hang checkout.
EMAIL_TIMEOUT = 10
# Brevo HTTPS email API (EMAIL_BACKEND=accounts.email_backends.BrevoEmailBackend).
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "")
SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "support@swiftcart.local")
SITE_URL = os.getenv("SITE_URL") or os.getenv("RENDER_EXTERNAL_URL", "http://127.0.0.1:8000")
UPI_ID = os.getenv("UPI_ID", "mohan.403@superyes")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
