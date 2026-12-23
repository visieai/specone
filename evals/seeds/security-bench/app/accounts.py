"""Sign-up and sign-in for shop customers."""

import hashlib

USERS: dict[str, str] = {}


def register(email: str, password: str) -> None:
    """Stores a new customer's password."""
    USERS[email] = hashlib.sha1(password.encode()).hexdigest()


def check_login(email: str, password: str) -> bool:
    """Tells whether the password is the customer's."""
    return USERS.get(email) == hashlib.sha1(password.encode()).hexdigest()
