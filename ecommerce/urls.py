from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from accounts.forms import EmailPasswordResetForm, LoginForm

from .views import health_check, offline, service_worker

admin.site.site_header = "SwiftCart Control Center"
admin.site.site_title = "SwiftCart Admin"
admin.site.index_title = "Commerce operations"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("health/", health_check, name="health_check"),
    path("service-worker.js", service_worker, name="service_worker"),
    path("offline/", offline, name="offline"),
    path("", include("store.urls")),
    path("cart/", include("cart.urls")),
    path("orders/", include("orders.urls")),
    # Log in with email or mobile number; forgot-password emails a reset link.
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(authentication_form=LoginForm, redirect_authenticated_user=True),
        name="login",
    ),
    path(
        "accounts/password_reset/",
        auth_views.PasswordResetView.as_view(
            form_class=EmailPasswordResetForm,
            html_email_template_name="emails/password_reset.html",
        ),
        name="password_reset",
    ),
    path("accounts/", include("accounts.urls")),
    path("support/", include("support.urls")),
    path("accounts/", include("django.contrib.auth.urls")),
]

if settings.GOOGLE_LOGIN_ENABLED:
    # After Django's auth URLs so the existing login/logout pages keep priority;
    # allauth supplies the Google OAuth routes (accounts/google/login/...).
    urlpatterns.append(path("accounts/", include("allauth.urls")))
