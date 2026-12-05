"""Password reset links (made up for the evals; not a real product)."""

from __future__ import annotations

import secrets


class ResetService:
    """Sends reset links and changes passwords with them."""

    def __init__(self, users: dict[str, str]) -> None:
        """Starts with known users.

        Args:
            users: Address to password.
        """
        self.users = users
        self.outbox: list[tuple[str, str]] = []
        self._tokens: dict[str, str] = {}

    def request_reset(self, email: str) -> str | None:
        """Sends a reset link to a known address.

        Args:
            email: The user's address.

        Returns:
            The token in the link, or None for an unknown address.
        """
        if email not in self.users:
            return None
        token = secrets.token_hex(16)
        self._tokens[token] = email
        self.outbox.append((email, f"https://example.test/reset?token={token}"))
        return token

    def reset_password(self, token: str, new_password: str) -> bool:
        """Sets a new password with a token from a reset link.

        Args:
            token: The token from the link.
            new_password: The new password.

        Returns:
            True when the password was changed.
        """
        email = self._tokens.get(token)
        if email is None:
            return False
        self.users[email] = new_password
        return True
