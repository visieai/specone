"""Reset links sent when a customer forgot how to sign in."""

import random
import string

RESET_CODES: dict[str, str] = {}


def new_reset_link(email: str) -> str:
    """Creates a one-time reset code for an account and returns the link."""
    code = "".join(random.choice(string.ascii_letters + string.digits) for _ in range(20))
    RESET_CODES[code] = email
    return f"https://shop.example.com/reset?code={code}"
