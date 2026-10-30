from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

class Coupon(models.Model):
    code = models.CharField(max_length=50, unique=True)
    valid_from = models.DateTimeField()
    valid_to = models.DateTimeField()
    discount = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(90)],
        help_text="Percentage discount",
    )
    active = models.BooleanField(default=True)
    first_order_only = models.BooleanField(
        default=False,
        help_text="Only customers without a previous (non-cancelled) order can use it.",
    )

    def __str__(self):
        return self.code

    def is_available_to(self, user):
        if not self.first_order_only or not user.is_authenticated:
            return True
        return not user.orders.exclude(status="cancelled").exists()
