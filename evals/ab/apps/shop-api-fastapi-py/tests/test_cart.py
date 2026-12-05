from tests.support import ShopTestCase


class CartTest(ShopTestCase):
    def test_needs_a_user(self):
        res = self.client.get("/cart")
        self.assertEqual(
            (res.status_code, res.json()), (401, {"detail": "Not authenticated"})
        )

    def test_empty_cart(self):
        res = self.client.get("/cart", headers=self.user())
        self.assertEqual(res.json(), {"items": [], "total_cents": 0})

    def test_add_item_and_total(self):
        mug = self.add_product("Mug", 1200, stock=5)
        cart = self.put_in_cart(mug["id"], 2)
        self.assertEqual(
            cart,
            {
                "items": [{"product_id": 1, "quantity": 2, "line_cents": 2400}],
                "total_cents": 2400,
            },
        )

    def test_carts_are_per_user(self):
        mug = self.add_product()
        self.put_in_cart(mug["id"], 1, user="ana")
        res = self.client.get("/cart", headers=self.user("ben"))
        self.assertEqual(res.json()["items"], [])

    def test_unknown_product_is_404(self):
        res = self.client.put(
            "/cart/items/9", json={"quantity": 1}, headers=self.user()
        )
        self.assertEqual(res.status_code, 404)

    def test_negative_quantity_is_422(self):
        mug = self.add_product()
        res = self.client.put(
            f"/cart/items/{mug['id']}", json={"quantity": -1}, headers=self.user()
        )
        self.assertEqual(res.status_code, 422)

    def test_remove_item(self):
        mug = self.add_product()
        self.put_in_cart(mug["id"], 1)
        res = self.client.delete(f"/cart/items/{mug['id']}", headers=self.user())
        self.assertEqual(res.status_code, 204)
        self.assertEqual(
            self.client.get("/cart", headers=self.user()).json()["items"], []
        )
        again = self.client.delete(f"/cart/items/{mug['id']}", headers=self.user())
        self.assertEqual(again.status_code, 404)
