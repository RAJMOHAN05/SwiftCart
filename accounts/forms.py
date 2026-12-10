import secrets

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordResetForm, UserCreationForm
from django.contrib.auth.models import User

from .models import Address, Profile
from .phone import normalize_phone
from .validators import EMAIL_ATTRS, NAME_ATTRS, PHONE_ATTRS, PIN_ATTRS, name_validator

OTP_ATTRS = {
    "inputmode": "numeric", "pattern": "[0-9]{6}", "placeholder": "6-digit code",
    "autocomplete": "one-time-code", "data-digits": "6", "title": "6-digit code from the SMS",
}


def unique_username(base):
    """Django still needs a username, so make one from the email or phone the user gave."""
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
            Profile.objects.get_or_create(user=user)
        return user


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Email or mobile number",
        max_length=254,
        widget=forms.TextInput(attrs={
            "autofocus": True, "autocomplete": "username", "placeholder": "you@example.com or 9876543210",
        }),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "That email/mobile number and password don’t match. Please try again.",
        "invalid_phone_login": (
            "That mobile number and password don’t match. A mobile number works with a password "
            "only after it is verified on your account, so use “Log in with mobile OTP” instead."
        ),
    }

    def get_invalid_login_error(self):
        # Same message whether or not the number has an account, so nothing is revealed.
        if normalize_phone(self.cleaned_data.get("username")):
            return forms.ValidationError(self.error_messages["invalid_phone_login"], code="invalid_login")
        return super().get_invalid_login_error()


class PhoneForm(forms.Form):
    phone = forms.CharField(
        label="Mobile number",
        widget=forms.TextInput(attrs={**PHONE_ATTRS, "autofocus": True}),
        help_text="Indian mobile number (+91). We’ll send a one-time code by SMS.",
    )

    def clean_phone(self):
        phone = normalize_phone(self.cleaned_data["phone"])
        if not phone:
            raise forms.ValidationError("Enter a 10-digit mobile number, e.g. 9876543210.")
        return phone


class OTPForm(forms.Form):
    code = forms.CharField(label="One-time code", widget=forms.TextInput(attrs={**OTP_ATTRS, "autofocus": True}))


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
