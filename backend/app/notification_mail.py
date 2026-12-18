"""Delivery adapter for a user's own notification. Preview is the default."""

from email.message import EmailMessage
import os
import smtplib
import ssl


def deliver(email, title, body, send=False):
    if not send:
        return {"mode": "preview", "subject": title, "message": body, "sent": False}
    keys = ("SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM")
    if not all(os.getenv(key) for key in keys):
        raise ValueError("SMTP is disabled. Use the local preview.")
    # Only operator-approved addresses may receive email in this pilot.
    recipients = {
        item.strip().lower() for item in os.getenv("SMTP_RECIPIENTS", "").split(",")
    }
    if email.lower() not in recipients or email.lower().endswith("@returnload.local"):
        raise ValueError("This address is not enrolled for delivery.")
    message = EmailMessage()
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = title
    message.set_content(body)
    with smtplib.SMTP_SSL(
        os.environ["SMTP_HOST"],
        int(os.getenv("SMTP_PORT", "465")),
        context=ssl.create_default_context(),
        timeout=5,
    ) as smtp:
        smtp.login(os.environ["SMTP_USERNAME"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)
    return {"mode": "smtp", "sent": True}
