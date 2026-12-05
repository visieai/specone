from tests.support import ShopTestCase


class OrdersTest(ShopTestCase):
    def test_checkout_creates_an_order_and_clears_the_cart(self):
        mug = self.add_product("Mug", 1200, stock=5)
        self.put_in_cart(mug["id"], 2)
        res = self.client.post("/orders", headers=self.user())
        self.assertEqual(res.status_code, 201)
        order = res.json()
        self.assertEqual(order["total_cents"], 2400)
        self.assertEqual(order["user"], "ana")
        self.assertEqual(order["created_at"], "2026-05-01T09:00:00Z")
        self.assertEqual(
            self.client.get("/cart", headers=self.user()).json()["items"], []
        )
        self.assertEqual(self.client.get("/products/1").json()["stock"], 3)

    def test_empty_cart_is_400(self):
        res = self.client.post("/orders", headers=self.user())
        self.assertEqual(
            (res.status_code, res.json()), (400, {"detail": "Cart is empty"})
        )

    def test_not_enough_stock_is_409(self):
        mug = self.add_product("Mug", 1200, stock=1)
        self.put_in_cart(mug["id"], 2)
        res = self.client.post("/orders", headers=self.user())
        self.assertEqual(res.status_code, 409)
        self.assertEqual(self.client.get("/products/1").json()["stock"], 1)

    def test_list_my_orders(self):
        mug = self.add_product("Mug", 1200, stock=5)
        self.put_in_cart(mug["id"], 1)
        self.client.post("/orders", headers=self.user())
        self.assertEqual(len(self.client.get("/orders", headers=self.user()).json()), 1)
        self.assertEqual(
            self.client.get("/orders", headers=self.user("ben")).json(), []
        )

    def test_get_my_order(self):
        mug = self.add_product("Mug", 1200, stock=5)
        self.put_in_cart(mug["id"], 1)
        order = self.client.post("/orders", headers=self.user()).json()
        res = self.client.get(f"/orders/{order['id']}", headers=self.user())
        self.assertEqual(res.json(), order)

    def test_unknown_order_is_404(self):
        self.assertEqual(
            self.client.get("/orders/5", headers=self.user()).status_code, 404
        )

    def test_orders_need_a_user(self):
        self.assertEqual(self.client.get("/orders").status_code, 401)
