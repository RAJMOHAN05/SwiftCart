from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Address
from .validators import GMAIL_ATTRS, PHONE_ATTRS, PIN_ATTRS, gmail_validator

class RegisterForm(UserCreationForm):
    email = forms.EmailField(
        validators=[gmail_validator],
        widget=forms.EmailInput(attrs=GMAIL_ATTRS),
        help_text="Use your Gmail address (ends in @gmail.com).",
    )

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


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
