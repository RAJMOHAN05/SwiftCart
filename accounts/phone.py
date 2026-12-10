"""Phone number helpers and the one-time-password (OTP) flow for mobile login.

Three providers are supported:

* ``textbee`` (free): the server makes the code and textbee.dev sends it as a normal SMS
  from your own Android phone's SIM. No card, no DLT; free plan = 50 SMS/day, 300/month.
* ``firebase``: Firebase Phone Auth sends the SMS and checks the code in the browser, then
  the browser posts a Firebase ID token that the server verifies here (needs Blaze billing).
* ``console`` (local development): the server makes the code itself and prints it in the
  terminal that runs ``manage.py runserver``, so phone login works with no account at all.
"""

import hmac
import logging
import re
import secrets
import time

from django.conf import settings
from django.core.cache import cache
from django.utils.crypto import salted_hmac

logger = logging.getLogger(__name__)

OTP_LENGTH = 6
OTP_TTL_SECONDS = 5 * 60
OTP_MAX_ATTEMPTS = 5
OTP_RESEND_SECONDS = 30
OTP_MAX_SENDS_PER_HOUR = 5
SESSION_KEY = "phone_otp"

_PHONE_RE = re.compile(r"^[6-9][0-9]{9}$")


def normalize_phone(raw):
    """Return the 10-digit Indian mobile number in ``raw``, or None.

    Accepts "9876543210", "+91 98765 43210", "09876543210" and "919876543210".
    """
    if not raw:
        return None
    digits = re.sub(r"\D", "", str(raw))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if _PHONE_RE.match(digits) else None


def e164(phone):
    return f"+91{phone}"


def provider():
    return settings.PHONE_OTP_PROVIDER


# --- console / textbee providers: server-made codes ---------------------------------------

SERVER_PROVIDERS = {"console", "textbee"}
TEXTBEE_URL = "https://api.textbee.dev/api/v1/gateway/send-sms"


class SmsSendError(Exception):
    pass


def uses_server_codes():
    return provider() in SERVER_PROVIDERS


def _send_textbee(phone, code):
    import requests

    body = {
        "recipients": [e164(phone)],
        "message": f"{code} is your SwiftCart login code. It expires in 5 minutes. Do not share it with anyone.",
    }
    if settings.TEXTBEE_DEVICE_ID:
        body["deviceId"] = settings.TEXTBEE_DEVICE_ID
    try:
        response = requests.post(
            TEXTBEE_URL, json=body, headers={"x-api-key": settings.TEXTBEE_API_KEY}, timeout=15
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        detail = getattr(getattr(exc, "response", None), "text", "")
        logger.warning("textbee SMS failed: %r %s", exc, detail[:300])
        raise SmsSendError("We couldn't send the SMS right now. Please try again in a minute.") from exc


def _bump(key, limit, ttl):
    """Count one use of ``key``; return False when ``limit`` is already reached."""
    count = cache.get(key, 0)
    if count >= limit:
        return False
    cache.set(key, count + 1, ttl)
    return True

def _hash(phone, code):
    return salted_hmac("swiftcart.phone-otp", f"{phone}:{code}").hexdigest()


def _send_count_key(phone):
    return f"phone-otp-sends:{phone}"


def client_ip(request):
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (forwarded.split(",")[0].strip() if forwarded else "") or request.META.get("REMOTE_ADDR", "")


def start_server_otp(request, phone):
    """Create a code for ``phone``, keep its hash in the session and send (or print) it.

    Returns ``(ok, message)``. ``ok`` is False when the user must wait before another code.
    """
    pending = request.session.get(SESSION_KEY)
    now = time.time()
    if pending and pending.get("phone") == phone and now - pending.get("sent_at", 0) < OTP_RESEND_SECONDS:
        wait = int(OTP_RESEND_SECONDS - (now - pending["sent_at"])) + 1
        return False, f"Please wait {wait} seconds before asking for a new code."

    if cache.get(_send_count_key(phone), 0) >= OTP_MAX_SENDS_PER_HOUR:
        return False, "Too many codes were sent to this number. Please try again in an hour."
    if not _bump(f"phone-otp-ip:{client_ip(request)}", settings.PHONE_OTP_MAX_PER_IP_HOUR, 60 * 60):
        return False, "Too many codes were requested from your network. Please try again in an hour."
    if not _bump(f"phone-otp-day:{time.strftime('%Y-%m-%d')}", settings.PHONE_OTP_DAILY_LIMIT, 24 * 60 * 60):
        return False, "Mobile login has reached today's SMS limit. Please log in with email for now."
    _bump(_send_count_key(phone), OTP_MAX_SENDS_PER_HOUR, 60 * 60)

    code = f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"
    if provider() == "textbee":
        try:
            _send_textbee(phone, code)
        except SmsSendError as exc:
            return False, str(exc)
    request.session[SESSION_KEY] = {
        "phone": phone,
        "hash": _hash(phone, code),
        "sent_at": now,
        "attempts": 0,
    }
    if provider() == "textbee":
        return True, f"We sent a 6-digit code by SMS to +91 {phone}."
    # Local development only: PHONE_OTP_PROVIDER=console is refused when DEBUG is off.
    logger.warning("\n\n    SwiftCart OTP for %s is %s (valid 5 minutes)\n", e164(phone), code)
    return True, "We sent a 6-digit code. While testing locally, it is printed in the server terminal."


start_console_otp = start_server_otp  # older name


def pending_phone(request):
    pending = request.session.get(SESSION_KEY)
    return pending.get("phone") if pending else None


def check_console_otp(request, code):
    """Return ``(phone, None)`` when ``code`` is right, else ``(None, error message)``."""
    pending = request.session.get(SESSION_KEY)
    if not pending:
        return None, "Your code has expired. Please ask for a new one."
    if time.time() - pending["sent_at"] > OTP_TTL_SECONDS:
        request.session.pop(SESSION_KEY, None)
        return None, "Your code has expired. Please ask for a new one."
    if pending["attempts"] >= OTP_MAX_ATTEMPTS:
        request.session.pop(SESSION_KEY, None)
        return None, "Too many wrong tries. Please ask for a new code."

    code = re.sub(r"\D", "", code or "")
    if not hmac.compare_digest(pending["hash"], _hash(pending["phone"], code)):
        pending["attempts"] += 1
        request.session[SESSION_KEY] = pending
        left = OTP_MAX_ATTEMPTS - pending["attempts"]
        if left <= 0:
            request.session.pop(SESSION_KEY, None)
            return None, "Too many wrong tries. Please ask for a new code."
        return None, f"That code is not right. {left} tries left."

    request.session.pop(SESSION_KEY, None)
    return pending["phone"], None


# --- firebase provider: verify the ID token the browser sends ----------------------------

class FirebaseTokenError(Exception):
    pass


def verify_firebase_token(token):
    """Check a Firebase ID token and return the 10-digit phone number it proves."""
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token

    if not token:
        raise FirebaseTokenError("Missing token.")
    try:
        claims = id_token.verify_firebase_token(
            token, google_requests.Request(), audience=settings.FIREBASE_PROJECT_ID
        )
    except Exception as exc:  # google-auth raises several error types
        logger.warning("Firebase token rejected: %r", exc)
        raise FirebaseTokenError("We could not verify that code. Please try again.") from exc

    if not claims or claims.get("iss") != f"https://securetoken.google.com/{settings.FIREBASE_PROJECT_ID}":
        raise FirebaseTokenError("We could not verify that code. Please try again.")
    if claims.get("firebase", {}).get("sign_in_provider") != "phone":
        raise FirebaseTokenError("This sign-in was not a phone number login.")
    phone = normalize_phone(claims.get("phone_number"))
    if not phone:
        raise FirebaseTokenError("Only Indian mobile numbers (+91) are supported.")
    return phone
