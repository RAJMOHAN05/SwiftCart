from django.conf import settings
from django.db import models
from django.utils import timezone
from datetime import timedelta
import uuid
from accounts.validators import gmail_validator, name_validator, phone_validator, pin_validator
from store.models import Product

class Order(models.Model):
    STATUS_CHOICES = [
        ("placed", "Order Placed"),
        ("confirmed", "Confirmed"),
        ("packed", "Packed"),
        ("shipped", "Shipped"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]
    PAYMENT_CHOICES = [
        ("cod", "Cash on Delivery"),
        ("upi", "UPI Payment"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        related_name="orders",
        on_delete=models.CASCADE,
    )
    full_name = models.CharField(max_length=150, validators=[name_validator])
    email = models.EmailField(validators=[gmail_validator])
    phone = models.CharField(max_length=15, validators=[phone_validator])
    address = models.CharField(max_length=250)
    city = models.CharField(max_length=100, validators=[name_validator])
    postal_code = models.CharField("PIN code", max_length=20, validators=[pin_validator])
    payment_method = models.CharField(max_length=10, choices=PAYMENT_CHOICES, default="cod")
    transaction_reference = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="placed")
    tracking_number = models.CharField(max_length=24, unique=True, blank=True, editable=False)
    estimated_delivery = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    coupon_code = models.CharField(max_length=50, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    paid = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order {self.id}"

    def get_total_cost(self):
        return self.total

    STATUS_PHRASES = {
        "placed": "has been placed",
        "confirmed": "is confirmed",
        "packed": "is packed and ready to ship",
        "shipped": "has shipped",
        "delivered": "has been delivered",
        "cancelled": "was cancelled",
    }

    CANCELLABLE_STATUSES = ("placed", "confirmed", "packed")

    @property
    def can_be_cancelled(self):
        """Customers may cancel until the parcel ships."""
        return self.status in self.CANCELLABLE_STATUSES

    @property
    def status_phrase(self):
        """Reads naturally after "Your order": "Your order has shipped"."""
        return self.STATUS_PHRASES.get(self.status, f"is {self.get_status_display().lower()}")

    def save(self, *args, **kwargs):
        if not self.tracking_number:
            self.tracking_number = f"SWC{uuid.uuid4().hex[:12].upper()}"
        if not self.estimated_delivery:
            self.estimated_delivery = timezone.localdate() + timedelta(days=5)
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, related_name="order_items", on_delete=models.PROTECT)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)

    def __str__(self):
        return str(self.id)

    def get_cost(self):
        return self.price * self.quantity


class OrderStatusEvent(models.Model):
    order = models.ForeignKey(Order, related_name="status_events", on_delete=models.CASCADE)
    status = models.CharField(max_length=20, choices=Order.STATUS_CHOICES)
    note = models.CharField(max_length=255)
    location = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Order #{self.order_id}: {self.get_status_display()}"
