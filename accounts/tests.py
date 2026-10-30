from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from orders.models import Order

from .models import Address


class AdminReportingTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user(
            username="manager",
            password="StrongPass123",
            is_staff=True,
        )
        self.buyer = User.objects.create_user(
            username="buyer",
            password="StrongPass123",
        )
        Order.objects.create(
            user=self.buyer,
            full_name="Buyer",
            email="buyer@example.com",
            phone="9999999999",
            address="Test Street",
            city="Delhi",
            postal_code="110001",
            subtotal=Decimal("1500.00"),
            total=Decimal("1500.00"),
        )

    def test_analytics_requires_staff(self):
        response = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(response.status_code, 302)
        self.client.force_login(self.staff)
        response = self.client.get(reverse("accounts:seller_dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Analytics dashboard")

    def test_csv_sales_report(self):
        self.client.force_login(self.staff)
        response = self.client.get(
            reverse("accounts:sales_report"),
            {"format": "csv"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn(b"TOTAL REVENUE", response.content)
        self.assertIn(b"UTR / Transaction Reference", response.content)

    def test_modern_admin_branding_and_styles_load(self):
        self.staff.is_superuser = True
        self.staff.save(update_fields=["is_superuser"])
        self.client.force_login(self.staff)
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Commerce Control Center")
        self.assertContains(response, "admin-modern.css")
        self.assertContains(response, "Manage orders")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class PasswordResetTests(TestCase):
    def test_forgot_password_flow_sets_a_new_password(self):
        import re
        from django.core import mail

        User.objects.create_user("forgetful", email="forgetful@example.com", password="OldPass-123x")
        login_page = self.client.get(reverse("login"))
        self.assertContains(login_page, reverse("password_reset"))

        response = self.client.post(reverse("password_reset"), {"email": "forgetful@example.com"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(mail.outbox[0].subject, "Reset your SwiftCart password")

        link = re.search(r"http://testserver(/accounts/reset/\S+/)", mail.outbox[0].body).group(1)
        set_password_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        self.client.post(set_password_url, {"new_password1": "NewPass-456y", "new_password2": "NewPass-456y"})
        self.assertTrue(self.client.login(username="forgetful", password="NewPass-456y"))

    def test_unknown_email_does_not_reveal_anything(self):
        from django.core import mail

        response = self.client.post(reverse("password_reset"), {"email": "nobody@example.com"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 0)


class AddressBookTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="saver", password="StrongPass123")
        self.client.force_login(self.user)

    def make(self, **extra):
        data = {"user": self.user, "full_name": "Saver", "phone": "9876543210",
                "address": "1 Park Street", "city": "Kolkata", "postal_code": "700016"}
        data.update(extra)
        return Address.objects.create(**data)

    def test_first_address_is_default_and_only_one_default(self):
        first = self.make()
        second = self.make(is_default=True)
        first.refresh_from_db()
        self.assertFalse(first.is_default)
        self.assertTrue(second.is_default)

    def test_deleting_default_promotes_next_address(self):
        first = self.make()
        second = self.make()
        first.delete()
        second.refresh_from_db()
        self.assertTrue(second.is_default)

    def test_add_address_from_address_book(self):
        response = self.client.post(reverse("accounts:addresses"), {
            "label": "work", "full_name": "Saver", "phone": "9876543210",
            "address": "2 Office Road", "city": "Pune", "postal_code": "411001",
        })
        self.assertRedirects(response, reverse("accounts:addresses"))
        self.assertEqual(self.user.addresses.get().label, "work")

    def test_cannot_touch_someone_elses_address(self):
        other = User.objects.create_user(username="other", password="StrongPass123")
        address = Address.objects.create(user=other, full_name="Other", phone="9876543210",
                                         address="X", city="Y", postal_code="700001")
        self.assertEqual(self.client.get(reverse("accounts:address_edit", args=[address.id])).status_code, 404)
        self.assertEqual(self.client.post(reverse("accounts:address_delete", args=[address.id])).status_code, 404)
        self.assertTrue(Address.objects.filter(id=address.id).exists())

    def test_delete_requires_post(self):
        address = self.make()
        self.assertEqual(self.client.get(reverse("accounts:address_delete", args=[address.id])).status_code, 405)
