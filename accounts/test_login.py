import re
from unittest import mock

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from . import phone as phone_otp
from .models import Profile
from .phone import normalize_phone


def printed_code(logs):
    return re.search(r"is (\d{6})", "\n".join(logs.output)).group(1)


class NormalizePhoneTests(TestCase):
    def test_accepts_common_formats(self):
        for raw in ["9876543210", "+91 98765 43210", "09876543210", "919876543210", "+91-98765-43210"]:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_phone(raw), "9876543210")

    def test_rejects_bad_numbers(self):
        for raw in ["", None, "12345", "5876543210", "98765432101", "+1 202 555 0101", "abc"]:
            with self.subTest(raw=raw):
                self.assertIsNone(normalize_phone(raw))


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

    def test_login_with_verified_mobile_and_password(self):
        user = User.objects.create_user("asha@example.com", email="asha@example.com", password="Strong-Pass-123")
        Profile.objects.create(user=user, phone="9876543210")
        for identifier in ["9876543210", "+91 98765 43210"]:
            with self.subTest(identifier=identifier):
                self.client.logout()
                response = self.client.post(reverse("login"), {"username": identifier, "password": "Strong-Pass-123"})
                self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)

    def test_old_username_still_works_and_wrong_password_fails(self):
        User.objects.create_user("manager", password="Strong-Pass-123")
        self.assertTrue(self.client.login(username="manager", password="Strong-Pass-123"))
        self.client.logout()
        response = self.client.post(reverse("login"), {"username": "manager", "password": "nope"})
        self.assertContains(response, "don’t match")

    def test_unknown_mobile_password_login_points_to_otp(self):
        response = self.client.post(reverse("login"), {"username": "7779997014", "password": "whatever-123"})
        self.assertContains(response, "only after it is verified on your account")
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(PHONE_OTP_PROVIDER="console")
    def test_login_page_labels_and_links(self):
        response = self.client.get(reverse("login"))
        self.assertContains(response, "Email or mobile number")
        self.assertContains(response, reverse("password_reset"))
        self.assertContains(response, reverse("accounts:phone_login"))

    def test_reviews_do_not_show_email_usernames(self):
        html = open("templates/store/product/detail.html").read()
        self.assertNotIn("review.user.username", html)


@override_settings(PHONE_OTP_PROVIDER="console")
class ConsoleOtpTests(TestCase):
    def setUp(self):
        cache.clear()

    def send(self, phone="98765 43210", **extra):
        with self.assertLogs("accounts.phone", "WARNING") as logs:
            response = self.client.post(reverse("accounts:phone_login"), {"phone": phone, **extra})
        return response, printed_code(logs)

    def test_new_number_creates_account_and_logs_in(self):
        response, code = self.send()
        self.assertRedirects(response, reverse("accounts:phone_verify"))
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code})
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)
        profile = Profile.objects.get(phone="9876543210")
        self.assertFalse(profile.user.has_usable_password())
        self.assertIsNotNone(profile.phone_verified_at)
        self.assertEqual(int(self.client.session["_auth_user_id"]), profile.user.id)

    def test_existing_number_logs_into_same_account(self):
        user = User.objects.create_user("asha@example.com", email="asha@example.com", password="x")
        Profile.objects.create(user=user, phone="9876543210")
        _, code = self.send()
        self.client.post(reverse("accounts:phone_verify"), {"code": code})
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.id)
        self.assertEqual(User.objects.count(), 1)

    def test_wrong_code_counts_tries_then_expires(self):
        self.send()
        for left in [4, 3, 2, 1]:
            response = self.client.post(reverse("accounts:phone_verify"), {"code": "000000"})
            if left:
                self.assertContains(response, f"{left} tries left")
        response = self.client.post(reverse("accounts:phone_verify"), {"code": "000000"})
        self.assertRedirects(response, reverse("accounts:phone_login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_resend_cooldown_and_hourly_limit(self):
        self.send()
        response = self.client.post(reverse("accounts:phone_login"), {"phone": "9876543210"})
        self.assertContains(response, "Please wait")
        cache.set("phone-otp-sends:9123456789", phone_otp.OTP_MAX_SENDS_PER_HOUR, 60)
        response = self.client.post(reverse("accounts:phone_login"), {"phone": "9123456789"})
        self.assertContains(response, "Too many codes")

    def test_expired_code_is_refused(self):
        _, code = self.send()
        session = self.client.session
        session[phone_otp.SESSION_KEY]["sent_at"] -= phone_otp.OTP_TTL_SECONDS + 1
        session.save()
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code})
        self.assertRedirects(response, reverse("accounts:phone_login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_invalid_number_shows_error(self):
        response = self.client.post(reverse("accounts:phone_login"), {"phone": "12345"})
        self.assertContains(response, "Enter a 10-digit mobile number")

    def test_logged_in_user_links_number(self):
        user = User.objects.create_user("asha@example.com", email="asha@example.com", password="Strong-Pass-123")
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("accounts:dashboard")), "Add mobile number")
        _, code = self.send()
        self.client.post(reverse("accounts:phone_verify"), {"code": code})
        self.assertEqual(user.profile.phone, "9876543210")
        self.client.logout()
        self.assertTrue(self.client.login(username="9876543210", password="Strong-Pass-123"))

    def test_cannot_link_number_owned_by_someone_else(self):
        owner = User.objects.create_user("owner", password="x")
        Profile.objects.create(user=owner, phone="9876543210")
        other = User.objects.create_user("other", password="x")
        self.client.force_login(other)
        _, code = self.send()
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code}, follow=True)
        self.assertContains(response, "already linked to another")
        self.assertFalse(Profile.objects.filter(user=other, phone="9876543210").exists())

    def test_next_is_kept_and_unsafe_next_ignored(self):
        _, code = self.send(next="/cart/")
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code, "next": "/cart/"})
        self.assertRedirects(response, "/cart/", fetch_redirect_response=False)
        self.client.logout()
        cache.clear()
        _, code = self.send(phone="9123456789", next="https://evil.example/")
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code, "next": "https://evil.example/"})
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)


@override_settings(PHONE_OTP_PROVIDER="")
class PhoneLoginOffTests(TestCase):
    def test_phone_pages_redirect_when_off(self):
        self.assertRedirects(self.client.get(reverse("accounts:phone_login")), reverse("login"))
        self.assertNotContains(self.client.get(reverse("login")), reverse("accounts:phone_login"))


@override_settings(PHONE_OTP_PROVIDER="firebase", FIREBASE_PROJECT_ID="swiftcart-test",
                   FIREBASE_API_KEY="public-web-key", FIREBASE_AUTH_DOMAIN="swiftcart-test.firebaseapp.com")
class FirebaseOtpTests(TestCase):
    def claims(self, **overrides):
        return {
            "iss": "https://securetoken.google.com/swiftcart-test",
            "aud": "swiftcart-test",
            "phone_number": "+919876543210",
            "firebase": {"sign_in_provider": "phone"},
            **overrides,
        }

    def test_page_loads_firebase_sdk_with_config(self):
        response = self.client.get(reverse("accounts:phone_login"))
        self.assertContains(response, "firebase-auth.js")
        self.assertContains(response, "swiftcart-test.firebaseapp.com")
        self.assertContains(response, "RecaptchaVerifier")

    @mock.patch("google.oauth2.id_token.verify_firebase_token")
    def test_valid_token_logs_in(self, verify):
        verify.return_value = self.claims()
        response = self.client.post(reverse("accounts:phone_firebase"), {"id_token": "token"})
        self.assertEqual(response.json(), {"ok": True, "redirect": reverse("accounts:dashboard")})
        self.assertEqual(verify.call_args.kwargs["audience"], "swiftcart-test")
        self.assertTrue(Profile.objects.filter(phone="9876543210").exists())
        self.assertIn("_auth_user_id", self.client.session)

    @mock.patch("google.oauth2.id_token.verify_firebase_token")
    def test_bad_tokens_are_refused(self, verify):
        cases = [
            ValueError("Token expired"),
            self.claims(iss="https://securetoken.google.com/other-project"),
            self.claims(firebase={"sign_in_provider": "password"}),
            self.claims(phone_number="+12025550101"),
        ]
        for case in cases:
            with self.subTest(case=case):
                verify.side_effect = case if isinstance(case, Exception) else None
                verify.return_value = None if isinstance(case, Exception) else case
                with self.assertLogs("accounts.phone", "WARNING") if isinstance(case, Exception) else _null():
                    response = self.client.post(reverse("accounts:phone_firebase"), {"id_token": "t"})
                self.assertEqual(response.status_code, 400)
                self.assertFalse(response.json()["ok"])
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertFalse(Profile.objects.exists())

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(reverse("accounts:phone_firebase")).status_code, 405)


class _null:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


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


@override_settings(PHONE_OTP_PROVIDER="textbee", TEXTBEE_API_KEY="tb-key", TEXTBEE_DEVICE_ID="dev1",
                   PHONE_OTP_DAILY_LIMIT=45, PHONE_OTP_MAX_PER_IP_HOUR=10)
class TextbeeOtpTests(TestCase):
    def setUp(self):
        cache.clear()

    @mock.patch("requests.post")
    def test_sends_sms_and_logs_in_with_that_code(self, post):
        post.return_value.raise_for_status.return_value = None
        response = self.client.post(reverse("accounts:phone_login"), {"phone": "7779997014"})
        self.assertRedirects(response, reverse("accounts:phone_verify"))
        kwargs = post.call_args.kwargs
        self.assertEqual(post.call_args.args[0], "https://api.textbee.dev/api/v1/gateway/send-sms")
        self.assertEqual(kwargs["headers"], {"x-api-key": "tb-key"})
        self.assertEqual(kwargs["json"]["recipients"], ["+917779997014"])
        self.assertEqual(kwargs["json"]["deviceId"], "dev1")
        code = re.search(r"^(\d{6}) is your SwiftCart login code", kwargs["json"]["message"]).group(1)
        response = self.client.post(reverse("accounts:phone_verify"), {"code": code})
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)
        self.assertTrue(Profile.objects.filter(phone="7779997014").exists())

    @mock.patch("requests.post")
    def test_send_failure_shows_message_and_no_code_is_kept(self, post):
        import requests
        post.side_effect = requests.ConnectionError("down")
        with self.assertLogs("accounts.phone", "WARNING"):
            response = self.client.post(reverse("accounts:phone_login"), {"phone": "7779997014"})
        self.assertContains(response, "couldn")
        self.assertNotIn(phone_otp.SESSION_KEY, self.client.session)

    @override_settings(PHONE_OTP_DAILY_LIMIT=1)
    @mock.patch("requests.post")
    def test_daily_cap_protects_free_quota(self, post):
        post.return_value.raise_for_status.return_value = None
        self.client.post(reverse("accounts:phone_login"), {"phone": "7779997014"})
        other = self.client_class()
        response = other.post(reverse("accounts:phone_login"), {"phone": "9123456789"})
        self.assertContains(response, "today")
        self.assertEqual(post.call_count, 1)

    @override_settings(PHONE_OTP_MAX_PER_IP_HOUR=2)
    @mock.patch("requests.post")
    def test_per_ip_cap(self, post):
        post.return_value.raise_for_status.return_value = None
        for number in ["7779997014", "9123456789"]:
            self.client_class().post(reverse("accounts:phone_login"), {"phone": number})
        response = self.client_class().post(reverse("accounts:phone_login"), {"phone": "9988776655"})
        self.assertContains(response, "your network")
        self.assertEqual(post.call_count, 2)
