import re
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse



class RegisterAndLoginTests(TestCase):
    def test_register_needs_no_username_and_logs_in(self):
        response = self.client.post(reverse("accounts:register"), {
            "full_name": "Asha Rao", "email": "Asha@Example.com",
            "password1": "Strong-Pass-123", "password2": "Strong-Pass-123",
        })
        self.assertRedirects(response, reverse("accounts:dashboard"))
        user = User.objects.get(email="asha@example.com")
        self.assertEqual(user.first_name, "Asha Rao")
        self.assertEqual(user.username, "asha@example.com")
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "Hey, Asha Rao!")

    def test_register_page_has_no_username_field(self):
        response = self.client.get(reverse("accounts:register"))
        self.assertNotContains(response, 'name="username"')
        self.assertContains(response, 'name="email"')

    def test_login_with_email_any_case(self):
        User.objects.create_user("asha@example.com", email="asha@example.com", password="Strong-Pass-123")
        response = self.client.post(reverse("login"), {"username": "ASHA@example.com ", "password": "Strong-Pass-123"})
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)

    def test_old_username_still_works_and_wrong_password_fails(self):
        User.objects.create_user("manager", password="Strong-Pass-123")
        self.assertTrue(self.client.login(username="manager", password="Strong-Pass-123"))
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "manager", "password": "nope"})
        self.assertContains(response, "don’t match")

    def test_login_page_is_email_only(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Email")
        self.assertContains(response, reverse("password_reset"))
        self.assertNotContains(response, "mobile OTP")
        self.assertNotContains(response, "mobile number")
        self.assertNotContains(self.client.get(reverse("accounts:register")), "mobile OTP")

    def test_phone_login_pages_are_gone(self):
        self.assertEqual(self.client.get("/accounts/phone/").status_code, 404)

    def test_reviews_do_not_show_email_usernames(self):
        html = open("templates/store/product/detail.html").read()
        self.assertNotIn("review.user.username", html)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ForgotPasswordTests(TestCase):
    def test_reset_by_email_then_login_with_email(self):
        User.objects.create_user("asha@example.com", email="asha@example.com", password="Old-Pass-123", first_name="Asha")
        response = self.client.post(reverse("password_reset"), {"email": "ASHA@example.com"})
        self.assertRedirects(response, reverse("password_reset_done"))
        message = mail.outbox[0]
        self.assertIn("Hi Asha", message.body)
        html = message.alternatives[0][0]
        self.assertIn("Reset my password", html)
        link = re.search(r"http://testserver(/accounts/reset/\S+/)", message.body).group(1)
        set_url = self.client.get(link, follow=True).redirect_chain[-1][0]
        response = self.client.post(set_url, {"new_password1": "New-Pass-456", "new_password2": "New-Pass-456"})
        self.assertRedirects(response, reverse("password_reset_complete"))
        response = self.client.post(reverse("login"), {"username": "asha@example.com", "password": "New-Pass-456"})
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)
        # A used link does not work twice.
        self.assertContains(self.client.get(link, follow=True), "doesn’t work")

    def test_google_only_account_can_set_password(self):
        user = User.objects.create_user("googler", email="g@example.com")
        user.set_unusable_password()
        user.save()
        self.client.post(reverse("password_reset"), {"email": "g@example.com"})
        self.assertEqual(len(mail.outbox), 1)

    def test_mail_failure_does_not_crash(self):
        User.objects.create_user("a", email="a@example.com", password="x")
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("smtp down")):
            with self.assertLogs("django.contrib.auth", "ERROR"):
                response = self.client.post(reverse("password_reset"), {"email": "a@example.com"})
        self.assertRedirects(response, reverse("password_reset_done"))


@override_settings(BREVO_API_KEY="test-key", EMAIL_BACKEND="accounts.email_backends.BrevoEmailBackend")
class BrevoBackendTests(TestCase):
    @mock.patch("accounts.email_backends.requests.post")
    def test_sends_through_brevo_api(self, post):
        post.return_value.raise_for_status.return_value = None
        msg = mail.EmailMultiAlternatives("Hi", "text body", "SwiftCart <shop@example.com>", ["Asha <a@example.com>"])
        msg.attach_alternative("<b>html</b>", "text/html")
        self.assertEqual(msg.send(), 1)
        payload = post.call_args.kwargs["json"]
        self.assertEqual(post.call_args.kwargs["headers"]["api-key"], "test-key")
        self.assertEqual(payload["sender"], {"email": "shop@example.com", "name": "SwiftCart"})
        self.assertEqual(payload["to"], [{"email": "a@example.com", "name": "Asha"}])
        self.assertEqual(payload["htmlContent"], "<b>html</b>")

    @override_settings(BREVO_API_KEY="")
    def test_missing_key_logs_instead_of_crashing(self):
        with self.assertLogs("accounts.email_backends", "ERROR"):
            self.assertEqual(mail.send_mail("Hi", "x", "a@example.com", ["b@example.com"]), 0)

