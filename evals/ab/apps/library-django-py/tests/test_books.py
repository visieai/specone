from tests.support import LibraryTestCase


class BooksTest(LibraryTestCase):
    def test_create_and_get(self):
        book = self.book("  Dune ", "Frank Herbert")
        self.assertEqual(
            book,
            {"id": 1, "title": "Dune", "author": "Frank Herbert", "available": True},
        )
        self.assertEqual(self.client.get("/books/1/").json(), book)

    def test_list(self):
        self.book("A")
        self.book("B")
        self.assertEqual(
            [b["title"] for b in self.client.get("/books/").json()], ["A", "B"]
        )

    def test_missing_fields_are_400(self):
        res = self.client.post("/books/", {"title": ""})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(set(res.json()["errors"]), {"title", "author"})

    def test_title_too_long(self):
        res = self.client.post("/books/", {"title": "x" * 201, "author": "a"})
        self.assertEqual(
            res.json()["errors"]["title"],
            ["Ensure this value has at most 200 characters."],
        )

    def test_invalid_json(self):
        res = self.client.post("/books/", b"{nope")
        self.assertEqual(
            (res.status_code, res.json()),
            (400, {"errors": {"__all__": ["Send a JSON object."]}}),
        )

    def test_unknown_book_and_route(self):
        self.assertEqual(self.client.get("/books/9/").status_code, 404)
        self.assertEqual(self.client.get("/nope/").status_code, 404)

    def test_method_not_allowed(self):
        res = self.client.delete("/books/")
        self.assertEqual(res.status_code, 405)
        self.assertEqual(res["Allow"], "GET, POST")
