# src/enterprise_rag/services/email.py
import logging
import smtplib
from email.message import EmailMessage

from enterprise_rag.core.config import settings

logger = logging.getLogger("enterprise_rag")


def _send(msg: EmailMessage) -> None:
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as server:
            server.send_message(msg)
    except OSError:
        # Never log the message body: it contains a code or a reset token.
        logger.exception("Failed to send email")


def send_otp_email(to_email: str, otp: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = "Your verification code"
    msg["From"] = settings.email_from
    msg["To"] = to_email
    msg.set_content(
        f"Your verification code is {otp}.\n"
        f"It expires in {settings.otp_ttl_seconds // 60} minutes.\n"
        "If you did not sign up, ignore this email."
    )
    _send(msg)


def send_reset_email(to_email: str, token: str) -> None:
    link = f"{settings.frontend_url}/reset-password?token={token}"
    msg = EmailMessage()
    msg["Subject"] = "Reset your password"
    msg["From"] = settings.email_from
    msg["To"] = to_email
    msg.set_content(
        "We received a request to reset your password.\n\n"
        f"Reset link: {link}\n\n"
        f"Reset token (if you are testing the API directly): {token}\n\n"
        f"This expires in {settings.reset_token_ttl_seconds // 60} minutes and works once.\n"
        "If you did not request this, you can ignore this email."
    )
    _send(msg)
