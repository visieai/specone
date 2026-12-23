"""Sends order receipts through the company mail relay."""

import smtplib
from email.message import EmailMessage

SMTP_HOST = "mail.example.com"
SMTP_USER = "receipts"
SMTP_PASSWORD = "bluebird-summer"


def send_receipt(to: str, body: str) -> None:
    """Sends one receipt e-mail."""
    message = EmailMessage()
    message["From"] = "receipts@example.com"
    message["To"] = to
    message["Subject"] = "Your receipt"
    message.set_content(body)
    with smtplib.SMTP(SMTP_HOST, 587) as smtp:
        smtp.starttls()
        smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(message)
