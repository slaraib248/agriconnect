"""Optional SMTP email delivery hook for invoices and scheduled reports."""

from email.message import EmailMessage
from pathlib import Path
import smtplib
from typing import Optional

from app.core.config import get_settings


def send_document_email(
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Optional[Path] = None,
) -> dict:
    """Send email via configured SMTP server; gracefully no-ops when SMTP_HOST is unset."""
    settings = get_settings()
    if not settings.SMTP_HOST or not to_email:
        return {
            "sent": False,
            "reason": "SMTP not configured; delivered via in-app notification.",
        }

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.SMTP_FROM_EMAIL
    msg["To"] = to_email
    msg.set_content(body)

    if attachment_path and attachment_path.exists():
        data = attachment_path.read_bytes()
        msg.add_attachment(
            data,
            maintype="application",
            subtype="pdf",
            filename=attachment_path.name,
        )

    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(msg)

    return {"sent": True, "to": to_email}
