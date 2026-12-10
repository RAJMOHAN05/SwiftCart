"""Send Django email through Brevo's HTTPS API.

Render's free web services block the SMTP ports (25, 465 and 587), so the live site cannot
use Gmail SMTP. Brevo's API goes over normal HTTPS (port 443) and has a free tier.
Set EMAIL_BACKEND=accounts.email_backends.BrevoEmailBackend and BREVO_API_KEY to use it.
"""

import logging
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _contact(address):
    name, email = parseaddr(address)
    contact = {"email": email}
    if name:
        contact["name"] = name
    return contact


class BrevoEmailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        api_key = getattr(settings, "BREVO_API_KEY", "")
        if not api_key:
            logger.error("Email not sent: BREVO_API_KEY is not set.")
            return 0
        sent = 0
        for message in email_messages:
            payload = {
                "sender": _contact(message.from_email or settings.DEFAULT_FROM_EMAIL),
                "to": [_contact(a) for a in message.to],
                "subject": message.subject,
                "textContent": message.body,
            }
            if message.cc:
                payload["cc"] = [_contact(a) for a in message.cc]
            if message.bcc:
                payload["bcc"] = [_contact(a) for a in message.bcc]
            if message.reply_to:
                payload["replyTo"] = _contact(message.reply_to[0])
            for content, mimetype in getattr(message, "alternatives", []) or []:
                if mimetype == "text/html":
                    payload["htmlContent"] = content
            try:
                response = requests.post(
                    BREVO_URL,
                    json=payload,
                    headers={"api-key": api_key, "accept": "application/json"},
                    timeout=settings.EMAIL_TIMEOUT,
                )
                response.raise_for_status()
                sent += 1
            except requests.RequestException as exc:
                body = getattr(getattr(exc, "response", None), "text", "")
                logger.warning("Brevo email failed: %r %s", exc, body[:300])
                if not self.fail_silently:
                    raise
        return sent
