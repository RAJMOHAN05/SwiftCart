from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

from .phone import normalize_phone


class EmailOrPhoneBackend(ModelBackend):
    """Log in with an email address or a 10-digit mobile number (or an old username)."""

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(get_user_model().USERNAME_FIELD)
        if not username or password is None:
            return None
        identifier = username.strip()

        query = Q(username__iexact=identifier)
        if "@" in identifier:
            query |= Q(email__iexact=identifier)
        phone = normalize_phone(identifier)
        if phone:
            query |= Q(profile__phone=phone)

        candidates = list(get_user_model().objects.filter(query).distinct()[:5])
        if not candidates:
            # Spend the same time as a real check so missing accounts are not obvious.
            get_user_model()().set_password(password)
            return None
        for user in candidates:
            if user.check_password(password) and self.user_can_authenticate(user):
                return user
        return None
