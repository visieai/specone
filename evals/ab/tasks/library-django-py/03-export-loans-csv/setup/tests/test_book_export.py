from tests.support import LibraryTestCase


class BookExportTest(LibraryTestCase):
    def test_books_as_csv(self):
        # {AC:BOOK-EXPORT-01}
        self.book("Dune", "Frank Herbert")
        res = self.client.get("/books/export/")
        self.assertEqual(res["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(
            res.content.decode().splitlines(),
            ["id,title,author", "1,Dune,Frank Herbert"],
        )
