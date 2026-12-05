"""Client for the payment provider (made up)."""

import json
import os
import urllib.request

PAYMENTS_URL = os.environ.get("PAYMENTS_URL", "https://payments.example.invalid/v1")


def charge(invoice_id: int, total_cents: int) -> dict[str, object]:
    """Asks the payment provider to charge an issued invoice."""
    body = json.dumps({"invoice": invoice_id, "amount": total_cents}).encode()
    request = urllib.request.Request(f"{PAYMENTS_URL}/charges", data=body, method="POST")
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read())
