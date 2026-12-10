import secrets

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Address
from .validators import EMAIL_ATTRS, NAME_ATTRS, PHONE_ATTRS, PIN_ATTRS, name_validator

def unique_username(base):
    """Django still needs a username, so make one from the email the user gave."""
    base = (base or "user")[:140]
    username = base
    while User.objects.filter(username__iexact=username).exists():
        username = f"{base}-{secrets.token_hex(3)}"
    return username


class RegisterForm(UserCreationForm):
    """Sign up with an email address and password; no username to remember."""

    full_name = forms.CharField(
        max_length=150, validators=[name_validator], widget=forms.TextInput(attrs=NAME_ATTRS)
    )
    email = forms.EmailField(
        widget=forms.EmailInput(attrs=EMAIL_ATTRS),
        help_text="Use any email address you check, e.g. Gmail, Outlook or Yahoo. You log in with it.",
    )

    class Meta:
        model = User
        fields = ["full_name", "email", "password1", "password2"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try logging in.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"]
        user.username = unique_username(user.email)
        user.first_name = self.cleaned_data["full_name"].strip()
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Email",
        max_length=254,
        widget=forms.TextInput(attrs={
            "autofocus": True, "autocomplete": "email", "inputmode": "email", "placeholder": "you@example.com",
        }),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "That email and password don’t match. Please try again.",
    }


class EmailPasswordResetForm(PasswordResetForm):
    """Also lets people who joined with Google set a password by email."""

    def get_users(self, email):
        return User._default_manager.filter(email__iexact=email, is_active=True)


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ["label", "full_name", "phone", "address", "city", "postal_code", "is_default"]
        widgets = {
            "label": forms.RadioSelect(),
            "address": forms.TextInput(attrs={"placeholder": "House number, street and area"}),
            "phone": forms.TextInput(attrs=PHONE_ATTRS),
            "postal_code": forms.TextInput(attrs=PIN_ATTRS),
        }
