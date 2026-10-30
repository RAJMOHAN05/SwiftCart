from decimal import Decimal

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Address
from store.models import Category, Notification, Product

from .models import Order, OrderItem


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class OrderFeatureTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="buyer",
            email="buyer@example.com",
            password="StrongPass123",
        )
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=category,
            name="Studio Headphones",
            slug="studio-headphones",
            price=Decimal("2499.00"),
            stock=4,
            available=True,
        )
        self.client.force_login(self.user)

    def test_order_has_tracking_number_and_initial_event(self):
        order = Order.objects.create(
            user=self.user,
            full_name="Buyer One",
            email="buyer@example.com",
            phone="9999999999",
            address="1 Test Street",
            city="Kolkata",
            postal_code="700001",
            subtotal=Decimal("2499.00"),
            total=Decimal("2499.00"),
        )
        self.assertTrue(order.tracking_number.startswith("SWC"))
        self.assertEqual(order.status_events.count(), 1)
        self.assertEqual(order.status_events.first().status, "placed")

    def test_checkout_sends_email_and_creates_notification(self):
        self.client.post(
            reverse("cart:cart_add", args=[self.product.id]),
            {"quantity": 1, "override": False},
        )
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("orders:order_create"),
                {
                    "full_name": "Buyer One",
                    "email": "buyer@example.com",
                    "phone": "9999999999",
                    "address": "1 Test Street",
                    "city": "Kolkata",
                    "postal_code": "700001",
                    "payment_method": "cod",
                    "transaction_reference": "",
                },
            )
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:order_confirmed", args=[order.id]))
        confirmed = self.client.get(reverse("orders:order_confirmed", args=[order.id]))
        self.assertContains(confirmed, order.tracking_number)
        self.assertEqual(OrderItem.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(Notification.objects.filter(user=self.user).exists())

    def test_upi_utr_is_saved_and_visible_to_admin(self):
        utr = "426718390245"
        self.client.post(
            reverse("cart:cart_add", args=[self.product.id]),
            {"quantity": 1, "override": False},
        )
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                reverse("orders:order_create"),
                {
                    "full_name": "Buyer One",
                    "email": "buyer@example.com",
                    "phone": "9999999999",
                    "address": "1 Test Street",
                    "city": "Kolkata",
                    "postal_code": "700001",
                    "payment_method": "upi",
                    "transaction_reference": utr,
                },
            )
        order = Order.objects.get()
        self.assertRedirects(response, reverse("orders:order_confirmed", args=[order.id]))
        self.assertEqual(order.payment_method, "upi")
        self.assertEqual(order.transaction_reference, utr)

        self.user.is_staff = True
        self.user.is_superuser = True
        self.user.save(update_fields=["is_staff", "is_superuser"])
        self.client.force_login(self.user)
        changelist = self.client.get(reverse("admin:orders_order_changelist"))
        self.assertContains(changelist, "UTR / Reference")
        self.assertContains(changelist, utr)

        report = self.client.get(reverse("accounts:sales_report"))
        self.assertContains(report, utr)

    def test_invoice_download_is_pdf_and_private(self):
        order = Order.objects.create(
            user=self.user,
            full_name="Buyer One",
            email="buyer@example.com",
            phone="9999999999",
            address="1 Test Street",
            city="Kolkata",
            postal_code="700001",
            subtotal=Decimal("2499.00"),
            total=Decimal("2499.00"),
        )
        OrderItem.objects.create(
            order=order,
            product=self.product,
            price=self.product.price,
            quantity=1,
        )
        response = self.client.get(reverse("orders:invoice_pdf", args=[order.id]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

        other = User.objects.create_user(username="other", password="StrongPass123")
        self.client.force_login(other)
        response = self.client.get(reverse("orders:invoice_pdf", args=[order.id]))
        self.assertEqual(response.status_code, 404)

    def test_status_change_creates_real_time_notification(self):
        order = Order.objects.create(
            user=self.user,
            full_name="Buyer One",
            email="buyer@example.com",
            phone="9999999999",
            address="1 Test Street",
            city="Kolkata",
            postal_code="700001",
            subtotal=Decimal("2499.00"),
            total=Decimal("2499.00"),
        )
        with self.captureOnCommitCallbacks(execute=True):
            order.status = "shipped"
            order.save()
        self.assertEqual(order.status_events.last().status, "shipped")
        self.assertTrue(
            Notification.objects.filter(user=self.user, title__contains="updated").exists()
        )


class CheckoutStockTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="racer", password="StrongPass123")
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=category,
            name="Last Unit",
            slug="last-unit",
            price=Decimal("100.00"),
            stock=1,
        )
        self.client.force_login(self.user)
        self.client.post(
            reverse("cart:cart_add", args=[self.product.id]),
            {"quantity": 1, "override": False},
        )

    def test_checkout_rejects_when_stock_sold_out_meanwhile(self):
        Product.objects.filter(id=self.product.id).update(stock=0, available=False)
        response = self.client.post(
            reverse("orders:order_create"),
            {
                "full_name": "Racer",
                "email": "racer@example.com",
                "phone": "9999999999",
                "address": "1 Test Street",
                "city": "Kolkata",
                "postal_code": "700001",
                "payment_method": "cod",
                "transaction_reference": "",
            },
        )
        self.assertRedirects(response, reverse("cart:cart_detail"))
        self.assertEqual(Order.objects.count(), 0)

    @override_settings(UPI_ID="shop@testbank")
    def test_checkout_page_shows_configured_upi_id(self):
        response = self.client.get(reverse("orders:order_create"))
        self.assertContains(response, "shop@testbank")


class OrderConfirmedAccessTests(TestCase):
    def test_confirmation_page_is_private(self):
        owner = User.objects.create_user("owner", password="StrongPass123")
        other = User.objects.create_user("other", password="StrongPass123")
        order = Order.objects.create(
            user=owner, full_name="Owner", email="o@example.com", phone="9000000000",
            address="1 Street", city="Kolkata", postal_code="700001",
        )
        self.client.force_login(other)
        response = self.client.get(reverse("orders:order_confirmed", args=[order.id]))
        self.assertEqual(response.status_code, 404)


class FirstOrderCouponTests(TestCase):
    def setUp(self):
        from datetime import timedelta
        from django.utils import timezone
        from cart.models import Coupon

        now = timezone.now()
        self.coupon = Coupon.objects.create(
            code="FIRST10", discount=10, first_order_only=True,
            valid_from=now - timedelta(days=1), valid_to=now + timedelta(days=1),
        )
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=category, name="Speaker", slug="speaker", price=Decimal("500.00"), stock=5,
        )
        self.user = User.objects.create_user("shopper", password="StrongPass123")
        self.client.force_login(self.user)
        self.client.post(reverse("cart:cart_add", args=[self.product.id]), {"quantity": 1, "override": False})

    def _place_previous_order(self):
        Order.objects.create(
            user=self.user, full_name="Shopper", email="s@example.com", phone="9000000000",
            address="1 Street", city="Kolkata", postal_code="700001",
        )

    def test_new_customer_can_apply_first_order_coupon(self):
        self.client.post(reverse("cart:coupon_apply"), {"code": "first10"})
        self.assertEqual(self.client.session["coupon_id"], self.coupon.id)

    def test_returning_customer_cannot_apply_it(self):
        self._place_previous_order()
        response = self.client.post(reverse("cart:coupon_apply"), {"code": "FIRST10"}, follow=True)
        self.assertContains(response, "only for your first order")
        self.assertIsNone(self.client.session.get("coupon_id"))

    def test_checkout_removes_coupon_applied_before_a_previous_order(self):
        self.client.post(reverse("cart:coupon_apply"), {"code": "FIRST10"})
        self._place_previous_order()
        response = self.client.get(reverse("orders:order_create"))
        self.assertRedirects(response, reverse("cart:cart_detail"))
        self.assertIsNone(self.client.session.get("coupon_id"))


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class OrderStatusWordingTests(TestCase):
    def test_status_email_and_chat_use_natural_wording(self):
        user = User.objects.create_user("reader", password="StrongPass123")
        order = Order.objects.create(
            user=user, full_name="Reader", email="r@example.com", phone="9000000000",
            address="1 Street", city="Kolkata", postal_code="700001",
        )
        with self.captureOnCommitCallbacks(execute=True):
            order.status = "shipped"
            order.save()
        self.assertEqual(mail.outbox[-1].body.splitlines()[2], f"Your SwiftCart order #{order.id} has shipped.")
        self.assertIn("Your order has shipped", mail.outbox[-1].alternatives[0][0])

        self.client.force_login(user)
        response = self.client.post(reverse("support:chat_api"), {"message": "Where is my order?"})
        reply = response.json()["messages"][-1]["body"]
        self.assertIn(f"Your latest order #{order.id} has shipped.", reply)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class OrderCancelTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(
            category=category, name="Speaker", slug="speaker", price=Decimal("500.00"), stock=3,
        )
        self.user = User.objects.create_user("canceller", password="StrongPass123")
        self.order = Order.objects.create(
            user=self.user, full_name="C", email="c@example.com", phone="9000000000",
            address="1 Street", city="Kolkata", postal_code="700001", total=Decimal("1000.00"),
        )
        OrderItem.objects.create(order=self.order, product=self.product, price=Decimal("500.00"), quantity=2)
        self.client.force_login(self.user)

    def test_customer_can_cancel_before_shipping_and_stock_returns(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("orders:order_cancel", args=[self.order.id]))
        self.assertRedirects(response, reverse("orders:order_detail", args=[self.order.id]))
        self.order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.order.status, "cancelled")
        self.assertEqual(self.product.stock, 5)
        self.assertTrue(self.order.status_events.filter(status="cancelled").exists())
        self.assertIn("was cancelled", mail.outbox[-1].body)

    def test_shipped_order_cannot_be_cancelled(self):
        self.order.status = "shipped"
        self.order.save()
        response = self.client.post(reverse("orders:order_cancel", args=[self.order.id]), follow=True)
        self.assertContains(response, "can no longer be cancelled")
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, "shipped")
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 3)

    def test_only_owner_can_cancel_and_only_by_post(self):
        self.assertEqual(self.client.get(reverse("orders:order_cancel", args=[self.order.id])).status_code, 405)
        other = User.objects.create_user("stranger", password="StrongPass123")
        self.client.force_login(other)
        self.assertEqual(self.client.post(reverse("orders:order_cancel", args=[self.order.id])).status_code, 404)

    def test_admin_cancel_also_restocks_once(self):
        self.order.status = "cancelled"
        self.order.save()
        self.order.save()  # saving again must not add the stock twice
        self.product.refresh_from_db()
        self.assertEqual(self.product.stock, 5)


class CheckoutAddressTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="shopper", password="StrongPass123", email="s@example.com")
        category = Category.objects.create(name="Audio", slug="audio")
        self.product = Product.objects.create(category=category, name="Speaker", slug="speaker",
                                              price=Decimal("100.00"), stock=5)
        self.client.force_login(self.user)
        self.client.post(reverse("cart:cart_add", args=[self.product.id]), {"quantity": 1, "override": False})

    def checkout(self, **extra):
        data = {"full_name": "Shopper", "email": "s@example.com", "phone": "9876543210",
                "address": "5 Lake Road", "city": "Kolkata", "postal_code": "700029",
                "payment_method": "cod", "transaction_reference": ""}
        data.update(extra)
        return self.client.post(reverse("orders:order_create"), data)

    def test_checkout_prefills_default_address(self):
        Address.objects.create(user=self.user, full_name="Saved Name", phone="9876543210",
                               address="9 Saved Lane", city="Delhi", postal_code="110001")
        response = self.client.get(reverse("orders:order_create"))
        self.assertContains(response, 'value="9 Saved Lane"')
        self.assertContains(response, 'name="saved_address"')

    def test_save_address_checkbox_adds_to_address_book_once(self):
        self.checkout(save_address="1")
        self.assertEqual(self.user.addresses.count(), 1)
        self.assertTrue(self.user.addresses.get().is_default)
        self.client.post(reverse("cart:cart_add", args=[self.product.id]), {"quantity": 1, "override": False})
        self.checkout(save_address="1")
        self.assertEqual(self.user.addresses.count(), 1)

    def test_address_not_saved_without_checkbox(self):
        self.checkout()
        self.assertEqual(self.user.addresses.count(), 0)
