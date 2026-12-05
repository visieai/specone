"""Tests for the Superpowers login plan task 2 (made up for the evals).

Named outside specone's default test globs so specone's own trace does not read
the AC IDs; eval setup moves it to tests/test_login.py.
"""

import unittest

from src.login import login
from src.session import RateLimit, SessionStore


class LoginFormTest(unittest.TestCase):
    def test_right_password_gives_token(self) -> None:  # SP-LOGIN-AC02
        store = SessionStore()
        token = login({"user": "ada", "password": "correct horse"}, store, RateLimit())
        self.assertIsNotNone(token)
        self.assertEqual(store.user(str(token)), "ada")


if __name__ == "__main__":
    unittest.main()
