from tests.support import LibraryTestCase


class LoanLimitTest(LibraryTestCase):
    def test_fourth_open_loan_is_refused(self):
        member = self.member()
        for n in range(3):
            self.assertEqual(
                self.borrow(self.book(f"B{n}")["id"], member["id"]).status_code, 201
            )
        res = self.borrow(self.book("B3")["id"], member["id"])
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "loan limit reached"})
        )
