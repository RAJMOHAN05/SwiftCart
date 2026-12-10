from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from orders.models import Order

from orders.forms import OrderCreateForm
from .forms import AddressForm, RegisterForm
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
            email="buyer@gmail.com",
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

        User.objects.create_user("forgetful", email="forgetful@gmail.com", password="OldPass-123x")
        login_page = self.client.get(reverse("login"))
        self.assertContains(login_page, reverse("password_reset"))

        response = self.client.post(reverse("password_reset"), {"email": "forgetful@gmail.com"})
        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(mail.outbox[0].subject, "Reset your SwiftCart password")

        link = re.search(r"http://testserver(/accounts/reset/\S+/)", mail.outbox[0].body).group(1)
        set_password_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        self.client.post(set_password_url, {"new_password1": "NewPass-456y", "new_password2": "NewPass-456y"})
        self.assertTrue(self.client.login(username="forgetful", password="NewPass-456y"))

    def test_unknown_email_does_not_reveal_anything(self):
        from django.core import mail

        response = self.client.post(reverse("password_reset"), {"email": "nobody@gmail.com"})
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


class InputRuleTests(TestCase):
    """Phone, PIN code and email rules shared by sign-up, address book and checkout."""

    def address_errors(self, **overrides):
        data = {"label": "home", "full_name": "Raj Mohan", "phone": "9876543210",
                "address": "1 Test Street", "city": "Kolkata", "postal_code": "700001"}
        data.update(overrides)
        return AddressForm(data).errors

    def test_valid_address_passes(self):
        self.assertEqual(self.address_errors(), {})

    def test_phone_must_be_ten_digits_only(self):
        for phone in ["98765abcde", "98765 43210", "+919876543210", "987654321", "12345678901", "1234567890"]:
            with self.subTest(phone=phone):
                self.assertIn("phone", self.address_errors(phone=phone))

    def test_pin_must_be_six_digits_only(self):
        for pin in ["70000", "7000011", "70O001", "000001", "700 01"]:
            with self.subTest(pin=pin):
                self.assertIn("postal_code", self.address_errors(postal_code=pin))

    def test_name_and_city_reject_digits(self):
        errors = self.address_errors(full_name="Raj123", city="K0lkata")
        self.assertIn("full_name", errors)
        self.assertIn("city", errors)

    def test_checkout_accepts_any_valid_email_and_lowercases_it(self):
        data = {"full_name": "Raj Mohan", "phone": "9876543210", "address": "1 Test Street",
                "city": "Kolkata", "postal_code": "700001", "payment_method": "cod"}
        for email in ["Raj@Gmail.com", "raj@yahoo.com", "Raj@Outlook.com", "raj@hotmail.co.in",
                      "raj.mohan@company.com", "raj+orders@mail.example.org"]:
            with self.subTest(email=email):
                form = OrderCreateForm({**data, "email": email})
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["email"], email.lower())
        for email in ["", "raj", "raj@", "@gmail.com", "raj@gmail", "raj @gmail.com"]:
            with self.subTest(email=email):
                self.assertIn("email", OrderCreateForm({**data, "email": email}).errors)

    def test_register_accepts_any_valid_unique_email(self):
        data = {"full_name": "Newbie Shopper", "password1": "Strong-Pass-123", "password2": "Strong-Pass-123"}
        self.assertIn("email", RegisterForm({**data, "email": ""}).errors)
        self.assertIn("email", RegisterForm({**data, "email": "not-an-email"}).errors)
        for email in ["newbie@gmail.com", "newbie@outlook.com", "newbie@yahoo.com", "newbie@company.com"]:
            with self.subTest(email=email):
                self.assertTrue(RegisterForm({**data, "email": email}).is_valid())
        User.objects.create_user("taken", email="taken@outlook.com", password="x")
        self.assertIn("email", RegisterForm({**data, "email": "Taken@Outlook.com"}).errors)

    def test_email_fields_do_not_restrict_to_gmail(self):
        for html in [str(RegisterForm()["email"]), str(OrderCreateForm()["email"])]:
            with self.subTest(html=html):
                self.assertIn('type="email"', html)
                self.assertNotIn("gmail", html.lower())
                self.assertNotIn("pattern=", html)

    def test_fields_carry_browser_hints(self):
        html = str(AddressForm()["phone"]) + str(AddressForm()["postal_code"])
        self.assertIn('data-digits="10"', html)
        self.assertIn('data-digits="6"', html)
        self.assertIn('inputmode="numeric"', html)


class GoogleLoginErrorPageTests(TestCase):
    def test_failed_google_login_shows_swiftcart_page(self):
        from allauth.socialaccount.helpers import render_authentication_error
        from django.test import RequestFactory
        from django.contrib.auth.models import AnonymousUser
        from django.contrib.sessions.middleware import SessionMiddleware

        request = RequestFactory().get("/accounts/google/login/callback/", HTTP_HOST="127.0.0.1")
        request.user = AnonymousUser()
        SessionMiddleware(lambda r: None).process_request(request)
        response = render_authentication_error(request, "google", error="unknown")
        self.assertEqual(response.status_code, 401)
        self.assertContains(response, "Google login", status_code=401)
        self.assertContains(response, "Back to login", status_code=401)
