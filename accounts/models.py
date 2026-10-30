from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

phone_validator = RegexValidator(r"^\+?[0-9 ]{10,15}$", "Enter a valid phone number, e.g. 98765 43210.")
pin_validator = RegexValidator(r"^[1-9][0-9]{5}$", "Enter a 6-digit PIN code.")


class Address(models.Model):
    LABEL_CHOICES = [("home", "Home"), ("work", "Work"), ("other", "Other")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="addresses", on_delete=models.CASCADE)
    label = models.CharField(max_length=10, choices=LABEL_CHOICES, default="home")
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15, validators=[phone_validator])
    address = models.CharField(max_length=250)
    city = models.CharField(max_length=100)
    postal_code = models.CharField("PIN code", max_length=20, validators=[pin_validator])
    is_default = models.BooleanField("Use as my default address", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_default", "-created_at"]
        verbose_name_plural = "addresses"

    def __str__(self):
        return f"{self.get_label_display()}: {self.full_name}, {self.city}"

    def save(self, *args, **kwargs):
        # A shopper's first address becomes the default, and only one can be default.
        if not self.pk and not Address.objects.filter(user=self.user).exists():
            self.is_default = True
        super().save(*args, **kwargs)
        if self.is_default:
            Address.objects.filter(user=self.user, is_default=True).exclude(pk=self.pk).update(is_default=False)

    def delete(self, *args, **kwargs):
        was_default = self.is_default
        user = self.user
        result = super().delete(*args, **kwargs)
        if was_default:
            next_address = Address.objects.filter(user=user).first()
            if next_address:
                Address.objects.filter(pk=next_address.pk).update(is_default=True)
        return result

    def as_order_fields(self):
        """The values a checkout form needs from this address."""
        return {
            "full_name": self.full_name,
            "phone": self.phone,
            "address": self.address,
            "city": self.city,
            "postal_code": self.postal_code,
        }
