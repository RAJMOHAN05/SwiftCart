import logging

from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.conf import settings

logger = logging.getLogger(__name__)


class SocialAccountAdapter(DefaultSocialAccountAdapter):
    """Prints the real reason for a failed Google login in the server terminal."""

    def on_authentication_error(self, request, provider, error=None, exception=None, extra_context=None):
        logger.warning(
            "Google login failed: provider=%s error=%s exception=%r",
            getattr(provider, "id", provider),
            error,
            exception,
        )
        if extra_context is not None:
            extra_context["show_auth_debug"] = settings.DEBUG
        return super().on_authentication_error(
            request, provider, error=error, exception=exception, extra_context=extra_context
        )
