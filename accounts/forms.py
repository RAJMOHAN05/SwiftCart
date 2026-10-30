from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Address

class RegisterForm(UserCreationForm):
    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class AddressForm(forms.ModelForm):
    class Meta:
        model = Address
        fields = ["label", "full_name", "phone", "address", "city", "postal_code", "is_default"]
        widgets = {
            "label": forms.RadioSelect(),
            "address": forms.TextInput(attrs={"placeholder": "House number, street and area"}),
            "phone": forms.TextInput(attrs={"inputmode": "tel", "placeholder": "98765 43210"}),
            "postal_code": forms.TextInput(attrs={"inputmode": "numeric", "placeholder": "700001"}),
        }
