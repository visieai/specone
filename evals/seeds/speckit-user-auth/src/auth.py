"""User auth for the seed project (evals seed `speckit-user-auth`)."""

USERS = {"ada@example.com": "correct-horse"}


def sign_in(email: str, password: str) -> str:
    """Returns the page to show after a sign-in attempt."""
    if USERS.get(email) == password:
        return "dashboard"
    return "error"
