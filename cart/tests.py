from datetime import timedelta
from decimal import Decimal
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from store.models import Category, Product
from .cart import Cart
from .models import Coupon

class CartTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Books", slug="books")
        self.product = Product.objects.create(
            category=category,
            name="Book",
            slug="book",
            price=Decimal("1000.00"),
            stock=5,
        )

    def test_cart_add(self):
        request = self.client.request().wsgi_request
        request.session = self.client.session
        cart = Cart(request)
        cart.add(self.product, quantity=2)
        self.assertEqual(len(cart), 2)

    def test_coupon_model(self):
        now = timezone.now()
        coupon = Coupon.objects.create(
            code="TEST10",
            valid_from=now - timedelta(days=1),
            valid_to=now + timedelta(days=1),
            discount=10,
        )
        self.assertEqual(coupon.discount, 10)


class CartBugfixTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=category,
            name="Speaker",
            slug="speaker",
            price=Decimal("500.00"),
            stock=3,
        )

    def _cart(self):
        request = self.client.request().wsgi_request
        request.session = self.client.session
        return Cart(request)

    def test_cart_add_counts_quantity_already_in_cart(self):
        url = reverse("cart:cart_add", args=[self.product.id])
        self.client.post(url, {"quantity": 2, "override": False})
        self.client.post(url, {"quantity": 2, "override": False})
        self.assertEqual(self.client.session["cart"][str(self.product.id)]["quantity"], 2)

    def test_expired_coupon_is_not_applied(self):
        now = timezone.now()
        coupon = Coupon.objects.create(
            code="OLD10",
            valid_from=now - timedelta(days=10),
            valid_to=now - timedelta(days=1),
            discount=10,
        )
        session = self.client.session
        session["coupon_id"] = coupon.id
        session.save()
        cart = self._cart()
        cart.add(self.product, quantity=1)
        self.assertIsNone(cart.coupon)
        self.assertEqual(cart.get_discount(), Decimal(0))

    def test_deleted_product_is_dropped_from_cart(self):
        self.client.post(
            reverse("cart:cart_add", args=[self.product.id]),
            {"quantity": 1, "override": False},
        )
        self.product.delete()
        response = self.client.get(reverse("cart:cart_detail"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.session["cart"], {})

    def test_subtotal_uses_current_product_price(self):
        cart = self._cart()
        cart.add(self.product, quantity=2)
        Product.objects.filter(id=self.product.id).update(price=Decimal("600.00"))
        self.assertEqual(cart.get_subtotal(), Decimal("1200.00"))

    def test_coupon_discount_is_rounded_to_paise(self):
        now = timezone.now()
        coupon = Coupon.objects.create(
            code="ROUND10",
            valid_from=now - timedelta(days=1),
            valid_to=now + timedelta(days=1),
            discount=10,
        )
        Product.objects.filter(id=self.product.id).update(price=Decimal("6897.00"), stock=5)
        session = self.client.session
        session["coupon_id"] = coupon.id
        session.save()
        cart = self._cart()
        cart.add(self.product, quantity=1)
        self.assertEqual(str(cart.get_discount()), "689.70")
        self.assertEqual(str(cart.get_total_price()), "6207.30")


class AjaxCartAddTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(category=category, name="Speaker", slug="speaker",
                                              price=Decimal("999.00"), stock=3)
        self.url = reverse("cart:cart_add", args=[self.product.id])

    def ajax_add(self, quantity):
        return self.client.post(self.url, {"quantity": quantity, "override": ""},
                                HTTP_X_REQUESTED_WITH="XMLHttpRequest")

    def test_background_add_returns_new_count_without_redirect(self):
        response = self.ajax_add(2)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"added": True, "message": "Speaker added to cart.", "count": 2})
        self.assertEqual(self.ajax_add(1).json()["count"], 3)

    def test_background_add_over_stock_is_refused(self):
        self.ajax_add(2)
        response = self.ajax_add(2)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["added"])
        self.assertEqual(response.json()["message"], "Only 3 units are available.")
        self.assertEqual(response.json()["count"], 2)

    def test_normal_form_post_still_redirects_to_cart(self):
        response = self.client.post(self.url, {"quantity": 1, "override": ""})
        self.assertRedirects(response, reverse("cart:cart_detail"))

    def test_pages_render_cart_forms_and_header_badge(self):
        page = self.client.get(self.product.get_absolute_url())
        self.assertContains(page, "js-cart-form")
        self.assertContains(page, "data-cart-count hidden")
        self.ajax_add(1)
        page = self.client.get(reverse("store:product_list"))
        self.assertContains(page, '<b class="sk-count" data-cart-count >1</b>', html=False)


class CartSummaryTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(category=category, name="Speaker", slug="speaker",
                                              price=Decimal("1000.00"), stock=3)
        self.client.post(reverse("cart:cart_add", args=[self.product.id]), {"quantity": 1, "override": ""})

    def test_discount_row_only_shows_when_there_is_a_discount(self):
        self.assertNotContains(self.client.get(reverse("cart:cart_detail")), "sk-discount")
        now = timezone.now()
        Coupon.objects.create(code="SAVE10", valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1), discount=10, active=True)
        self.client.post(reverse("cart:coupon_apply"), {"code": "SAVE10"})
        self.assertContains(self.client.get(reverse("cart:cart_detail")), "sk-discount")
