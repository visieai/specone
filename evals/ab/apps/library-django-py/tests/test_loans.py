from datetime import UTC, datetime

from minidjango import timezone
from tests.support import LibraryTestCase


class LoansTest(LibraryTestCase):
    def test_borrow(self):
        book, member = self.book(), self.member()
        res = self.borrow(book["id"], member["id"])
        self.assertEqual(res.status_code, 201)
        expected = {
            "id": 1,
            "book_id": 1,
            "member_id": 1,
            "borrowed_on": "2026-05-01",
            "due_on": "2026-05-15",
            "returned_on": None,
            "renewals": 0,
            "overdue": False,
        }
        self.assertEqual({k: res.json()[k] for k in expected}, expected)
        self.assertFalse(self.client.get("/books/1/").json()["available"])

    def test_book_on_loan_is_409(self):
        book = self.book()
        self.borrow(book["id"], self.member("Ana")["id"])
        res = self.borrow(book["id"], self.member("Ben")["id"])
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "book is already on loan"})
        )

    def test_bad_ids(self):
        self.assertEqual(self.borrow("x", 1).status_code, 400)
        self.assertEqual(self.borrow(5, 5).status_code, 404)

    def test_return(self):
        book, member = self.book(), self.member()
        loan = self.borrow(book["id"], member["id"]).json()
        res = self.client.post(f"/loans/{loan['id']}/return/")
        self.assertEqual(res.json()["returned_on"], "2026-05-01")
        self.assertTrue(self.client.get("/books/1/").json()["available"])
        self.assertEqual(
            self.client.post(f"/loans/{loan['id']}/return/").status_code, 409
        )

    def test_renew_moves_the_due_date(self):
        loan = self.borrow(self.book()["id"], self.member()["id"]).json()
        res = self.client.post(f"/loans/{loan['id']}/renew/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["renewals"], 1)
        self.assertGreater(res.json()["due_on"], loan["due_on"])

    def test_overdue_flag(self):
        loan = self.borrow(self.book()["id"], self.member()["id"]).json()
        with timezone.freeze(datetime(2026, 5, 20, tzinfo=UTC)):
            self.assertTrue(self.client.get(f"/loans/{loan['id']}/").json()["overdue"])

    def test_loan_list_and_detail(self):
        loan = self.borrow(self.book()["id"], self.member()["id"]).json()
        self.assertEqual(
            [x["id"] for x in self.client.get("/loans/").json()], [loan["id"]]
        )
        self.assertEqual(self.client.get("/loans/9/").status_code, 404)
        self.assertEqual(self.client.get("/loans/1/return/").status_code, 405)
