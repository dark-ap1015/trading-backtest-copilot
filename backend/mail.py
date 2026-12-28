"""Waitlist emails, sent through Gmail with an app password.

A failed email never stops a sign-up or an approval: it is logged and reported as not sent.
"""

import logging
import smtplib
import ssl
from email.message import EmailMessage

import certifi

from backend.settings import settings

logger = logging.getLogger(__name__)

PRODUCT = "Floorline AI"


def _tls() -> ssl.SSLContext:
    """Verify Gmail's certificate. Some Python installs, such as python.org's on a Mac, have no
    certificate list of their own, so add the one the project installs."""
    context = ssl.create_default_context()
    context.load_verify_locations(certifi.where())
    return context


def send(to: str, subject: str, body: str) -> bool:
    """True if Gmail accepted the message. False if email is off or sending failed."""
    if not settings.email_enabled:
        return False
    message = EmailMessage()
    message["From"] = f"{PRODUCT} <{settings.gmail_address}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15, context=_tls()) as server:
            server.login(settings.gmail_address, settings.gmail_app_password.replace(" ", ""))  # shown with spaces
            server.send_message(message)
    except (OSError, smtplib.SMTPException, ValueError) as e:
        # Only the kind of error: the details can contain the recipient's address, and errors go to a webhook.
        logger.error("An email could not be sent (%s)", type(e).__name__)
        return False
    return True


def send_waitlisted(to: str) -> bool:
    return send(
        to,
        f"You're on the {PRODUCT} waitlist",
        f"""Thanks for signing up for {PRODUCT}.

You're on the waitlist. We're letting a few traders in at a time, and we'll email you when your account is approved.

If you didn't sign up, you can ignore this email, or reply to ask us to remove the account.
""",
    )


def send_approved(to: str) -> bool:
    return send(
        to,
        f"You're in: your {PRODUCT} account is approved",
        f"""Your {PRODUCT} account is approved. You can now test a strategy.

Log in: {settings.app_url.rstrip("/")}/login

{PRODUCT} is an educational tool, not financial advice, and is not affiliated with any prop firm.
""",
    )
