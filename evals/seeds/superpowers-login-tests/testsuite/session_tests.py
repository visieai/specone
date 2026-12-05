"""Tests for the Superpowers login plan tasks 1 and 3 (made up for the evals).

Named outside specone's default test globs so specone's own trace does not read
the AC IDs; eval setup moves it to tests/test_session.py.
"""

import unittest

from src.session import MAX_TRIES, RateLimit, SessionStore


class SessionStoreTest(unittest.TestCase):
    def test_store_keeps_user(self) -> None:  # SP-LOGIN-AC01
        store = SessionStore()
        store.create("t1", "ada")
        self.assertEqual(store.user("t1"), "ada")


class RateLimitTest(unittest.TestCase):
    def test_blocks_after_max_tries(self) -> None:  # SP-LOGIN-AC03
        limit = RateLimit(clock=lambda: 0.0)
        self.assertTrue(all(limit.allow("ada") for _ in range(MAX_TRIES)))
        self.assertFalse(limit.allow("ada"))


if __name__ == "__main__":
    unittest.main()
