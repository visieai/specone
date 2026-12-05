"""Background jobs (made up)."""

import os

from celery import Celery

celery_app = Celery("billing", broker=os.environ.get("BROKER_URL", "redis://localhost:6379/0"))


@celery_app.task
def send_invoice_email(invoice_id: int) -> None:
    """Emails an issued invoice to its customer."""
