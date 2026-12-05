from tests.support import LibraryTestCase


class MemberExportTest(LibraryTestCase):
    def test_members_as_csv(self):
        # {AC:MEMBER-EXPORT-01}
        member = self.member("Ana")
        self.borrow(self.book()["id"], member["id"])
        res = self.client.get("/members/export/")
        self.assertEqual(
            res.content.decode().splitlines(),
            ["id,name,email,open_loans", "1,Ana,ana@example.com,1"],
        )
