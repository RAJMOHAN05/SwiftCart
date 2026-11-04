from django.conf import settings


def social_login(request):
    return {"google_login_enabled": settings.GOOGLE_LOGIN_ENABLED}
