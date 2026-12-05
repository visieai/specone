from tests.support import LibraryTestCase


class MembersTest(LibraryTestCase):
    def test_create_and_list(self):
        member = self.member("Ana", "Ana@Example.com")
        self.assertEqual(member, {"id": 1, "name": "Ana", "email": "ana@example.com"})
        self.assertEqual(self.client.get("/members/").json(), [member])
        self.assertEqual(self.client.get("/members/1/").json(), member)

    def test_bad_email(self):
        res = self.client.post("/members/", {"name": "Ana", "email": "nope"})
        self.assertEqual(
            res.json()["errors"], {"email": ["Enter a valid email address."]}
        )

    def test_duplicate_email_is_409(self):
        self.member("Ana", "ana@example.com")
        res = self.client.post("/members/", {"name": "Ann", "email": "ANA@example.com"})
        self.assertEqual(
            (res.status_code, res.json()),
            (409, {"error": "a member with this email already exists"}),
        )

    def test_member_loans(self):
        member = self.member()
        book = self.book()
        self.borrow(book["id"], member["id"])
        loans = self.client.get(f"/members/{member['id']}/loans/").json()
        self.assertEqual([x["book_id"] for x in loans], [book["id"]])
        self.assertEqual(self.client.get("/members/9/loans/").status_code, 404)
