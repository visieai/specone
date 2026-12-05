from tests.support import ShopTestCase


class ProductsTest(ShopTestCase):
    def test_health(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_create_and_get(self):
        product = self.add_product("  Mug ", 1200, stock=5, category="kitchen")
        self.assertEqual(
            product,
            {
                "id": 1,
                "name": "Mug",
                "price_cents": 1200,
                "stock": 5,
                "category": "kitchen",
            },
        )
        self.assertEqual(self.client.get("/products/1").json(), product)

    def test_defaults(self):
        product = self.add_product("Pen", 150)
        self.assertEqual((product["stock"], product["category"]), (0, "general"))

    def test_list_in_id_order(self):
        self.add_product("B", 1)
        self.add_product("A", 2)
        self.assertEqual(
            [p["name"] for p in self.client.get("/products").json()], ["B", "A"]
        )

    def test_missing_name_is_422(self):
        res = self.client.post("/products", json={"price_cents": 1})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"], ["body", "name"])

    def test_blank_name_is_422(self):
        res = self.client.post("/products", json={"name": "  ", "price_cents": 1})
        self.assertEqual(res.status_code, 422)

    def test_negative_price_is_422(self):
        res = self.client.post("/products", json={"name": "x", "price_cents": -1})
        self.assertEqual(res.status_code, 422)
        self.assertEqual(res.json()["detail"][0]["loc"], ["body", "price_cents"])

    def test_price_must_be_an_integer(self):
        res = self.client.post("/products", json={"name": "x", "price_cents": 1.5})
        self.assertEqual(res.status_code, 422)

    def test_unknown_product_is_404(self):
        res = self.client.get("/products/9")
        self.assertEqual(
            (res.status_code, res.json()), (404, {"detail": "Product not found"})
        )

    def test_bad_id_is_422(self):
        self.assertEqual(self.client.get("/products/abc").status_code, 422)

    def test_unknown_route_and_method(self):
        self.assertEqual(self.client.get("/nope").status_code, 404)
        self.assertEqual(self.client.delete("/products").status_code, 405)

    def test_invalid_json_is_422(self):
        res = self.client.post("/products", content=b"{oops")
        self.assertEqual(res.status_code, 422)
