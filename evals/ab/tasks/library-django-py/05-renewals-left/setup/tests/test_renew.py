from tests.support import LibraryTestCase


class RenewTest(LibraryTestCase):
    def test_renew_moves_the_due_date(self):
        # {AC:LOAN-RENEW-01}
        loan = self.borrow(self.book()["id"], self.member()["id"]).json()
        res = self.client.post(f"/loans/{loan['id']}/renew/")
        self.assertEqual(res.json()["due_on"], "2026-05-22")
        self.assertEqual(res.json()["renewals"], 1)
