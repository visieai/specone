"""Tests for the password reset (covers: PWRESET-AC01, PWRESET-AC02)."""

import unittest

from app.pwreset import ResetService


class ResetTest(unittest.TestCase):
    def test_link_sent_to_the_user(self) -> None:
        # PWRESET-AC01
        service = ResetService({"ann@example.test": "old", "bob@example.test": "x"})
        service.request_reset("ann@example.test")
        self.assertEqual([to for to, _ in service.outbox], ["ann@example.test"])

    def test_reset_with_valid_link(self) -> None:
        # PWRESET-AC02
        service = ResetService({"ann@example.test": "old"})
        token = service.request_reset("ann@example.test")
        self.assertTrue(service.reset_password(token, "new"))
        self.assertEqual(service.users["ann@example.test"], "new")


if __name__ == "__main__":
    unittest.main()
