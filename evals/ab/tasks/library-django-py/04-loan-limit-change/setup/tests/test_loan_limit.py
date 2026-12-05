from tests.support import LibraryTestCase


class LoanLimitTest(LibraryTestCase):
    def test_fourth_open_loan_is_refused(self):
        # {AC:LOAN-LIMIT-01}
        member = self.member()
        for n in range(3):
            self.assertEqual(
                self.borrow(self.book(f"B{n}")["id"], member["id"]).status_code, 201
            )
        res = self.borrow(self.book("B3")["id"], member["id"])
        self.assertEqual(
            (res.status_code, res.json()), (409, {"error": "loan limit reached"})
        )

    def test_returned_loans_do_not_count(self):
        # {AC:LOAN-LIMIT-02}
        member = self.member()
        loans = [
            self.borrow(self.book(f"B{n}")["id"], member["id"]).json() for n in range(3)
        ]
        self.client.post(f"/loans/{loans[0]['id']}/return/")
        self.assertEqual(
            self.borrow(self.book("B3")["id"], member["id"]).status_code, 201
        )
