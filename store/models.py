from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg
from django.urls import reverse
from django.utils import timezone

class Category(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.CharField(max_length=220, blank=True)
    icon = models.CharField(max_length=10, default="✨")

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("store:product_list_by_category", args=[self.slug])


class Brand(models.Model):
    TILE_COLORS = [("lime", "Lime"), ("pink", "Pink"), ("sky", "Sky"), ("peach", "Peach")]

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    tagline = models.CharField(max_length=160, blank=True)
    tile_color = models.CharField(max_length=10, choices=TILE_COLORS, default="peach")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("store:product_list_by_brand", args=[self.slug])


class Product(models.Model):
    category = models.ForeignKey(Category, related_name="products", on_delete=models.CASCADE)
    brand = models.ForeignKey(Brand, related_name="products", on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=200, unique=True)
    short_description = models.CharField(max_length=220, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    original_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    stock = models.PositiveIntegerField(default=0)
    image_url = models.URLField(blank=True)
    badge = models.CharField(max_length=40, blank=True)
    featured = models.BooleanField(default=False)
    available = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["available", "featured"],
                name="store_prod_avail_feature_idx",
            ),
            models.Index(fields=["slug"], name="store_product_slug_idx"),
        ]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("store:product_detail", args=[self.id, self.slug])

    @property
    def discount_percentage(self):
        if self.original_price and self.original_price > self.price:
            return round((self.original_price - self.price) * 100 / self.original_price)
        return 0

    @property
    def average_rating(self):
        if hasattr(self, "calculated_rating"):
            return round(self.calculated_rating or 0, 1)
        value = self.reviews.aggregate(avg=Avg("rating"))["avg"]
        return round(value or 0, 1)

    @property
    def review_count(self):
        if hasattr(self, "calculated_review_count"):
            return self.calculated_review_count
        return self.reviews.count()

    @property
    def in_stock(self):
        return self.available and self.stock > 0

    @property
    def gallery(self):
        """Main photo first, then the extra gallery photos."""
        urls = [self.image_url] if self.image_url else []
        urls += [image.image_url for image in self.images.all() if image.image_url not in urls]
        return urls


class ProductImage(models.Model):
    product = models.ForeignKey(Product, related_name="images", on_delete=models.CASCADE)
    image_url = models.URLField()
    position = models.PositiveSmallIntegerField(default=0, help_text="Lower numbers show first.")

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.product} photo {self.position}"


class Review(models.Model):
    product = models.ForeignKey(Product, related_name="reviews", on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="reviews", on_delete=models.CASCADE)
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=100)
    comment = models.TextField(max_length=1000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "user"],
                name="one_review_per_user_per_product",
            )
        ]

    def __str__(self):
        return f"{self.product} — {self.rating}/5"

    @property
    def verified_purchase(self):
        return self.user.orders.filter(
            status="delivered",
            items__product=self.product,
        ).exists()


class WishlistItem(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="wishlist_items", on_delete=models.CASCADE)
    product = models.ForeignKey(Product, related_name="wishlisted_by", on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="unique_wishlist_product",
            )
        ]

    def __str__(self):
        return f"{self.user} — {self.product}"


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=140)
    message = models.CharField(max_length=255)
    icon = models.CharField(max_length=50, default="bi-bell")
    url = models.CharField(max_length=255, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user}: {self.title}"


class RecentlyViewed(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    session_key = models.CharField(max_length=80, blank=True)
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="recent_views")
    viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-viewed_at"]

    def __str__(self):
        return self.product.name


class FlashSale(models.Model):
    title = models.CharField(max_length=80, default="Flash sale is live")
    subtitle = models.CharField(max_length=160, default="Popular picks at special prices while stocks last.")
    link = models.CharField(max_length=255, default="/shop/?sort=price_low", help_text="Where the Shop deals button goes.")
    starts_at = models.DateTimeField(default=timezone.now)
    ends_at = models.DateTimeField()
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["ends_at"]

    def __str__(self):
        return self.title

    @classmethod
    def current(cls):
        """The running sale that ends soonest, or None when no sale is live."""
        now = timezone.now()
        return cls.objects.filter(active=True, starts_at__lte=now, ends_at__gt=now).first()
