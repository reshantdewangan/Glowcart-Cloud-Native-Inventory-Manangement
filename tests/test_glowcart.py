"""
Automated Unit, API, RBAC, Inventory Consistency, and End-to-End Checkout Tests
for GlowCart Microservices.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

# Configure isolated temporary SQLite DB before importing services
_TMP_DIR = tempfile.TemporaryDirectory()
_TEST_DB_PATH = Path(_TMP_DIR.name) / "test_glowcart.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB_PATH}"
os.environ["JWT_SECRET"] = "test-secret-key"

import services.inventory_service.main as inv_mod  # noqa: E402
import services.order_service.main as ord_mod  # noqa: E402
import services.product_service.main as prod_mod  # noqa: E402
from shared.seed import seed_initial_data  # noqa: E402


class _TestClientTransport(httpx.BaseTransport):
    """Synchronous httpx.BaseTransport backed by Starlette TestClient for inter-service calls."""

    def __init__(self, test_client: TestClient) -> None:
        self._client = test_client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        path = request.url.raw_path.decode("ascii")
        resp = self._client.request(
            method=request.method,
            url=path,
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(
            status_code=resp.status_code,
            headers=resp.headers,
            content=resp.content,
            request=request,
        )


class GlowCartEndToEndTestSuite(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        seed_initial_data()
        cls.inv_client = TestClient(inv_mod.app)
        cls.prod_client = TestClient(prod_mod.app)
        cls.ord_client = TestClient(ord_mod.app)

        # Wire real inter-service REST calls over TestClient transports
        inv_transport = _TestClientTransport(cls.inv_client)
        prod_transport = _TestClientTransport(cls.prod_client)

        prod_mod._custom_inventory_transport = inv_transport
        inv_mod._custom_product_transport = prod_transport
        ord_mod._custom_inventory_transport = inv_transport
        ord_mod._custom_product_transport = prod_transport

        # Obtain tokens for seeded admin & customer
        admin_resp = cls.ord_client.post(
            "/auth/login", json={"email": "admin@glowcart.com", "password": "Admin@123"}
        )
        assert admin_resp.status_code == 200
        cls.admin_token = admin_resp.json()["access_token"]

        cust_resp = cls.ord_client.post(
            "/auth/login", json={"email": "ananya@glowcart.com", "password": "Glow@123"}
        )
        assert cust_resp.status_code == 200
        cls.cust_token = cust_resp.json()["access_token"]

    @classmethod
    def tearDownClass(cls) -> None:
        _TMP_DIR.cleanup()

    def _auth(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_01_health_and_prometheus_metrics(self):
        for client, name in [
            (self.prod_client, "product-service"),
            (self.inv_client, "inventory-service"),
            (self.ord_client, "order-service"),
        ]:
            h = client.get("/health")
            self.assertEqual(h.status_code, 200)
            self.assertEqual(h.json()["service"], name)

            m = client.get("/metrics")
            self.assertEqual(m.status_code, 200)
            self.assertIn("glowcart_http_requests_total", m.text)

    def test_02_catalog_search_and_filters(self):
        cats = self.prod_client.get("/categories")
        self.assertEqual(cats.status_code, 200)
        self.assertGreaterEqual(len(cats.json()["categories"]), 4)

        all_prods = self.prod_client.get("/products")
        self.assertEqual(all_prods.status_code, 200)
        self.assertGreaterEqual(all_prods.json()["total_products"], 12)

        skincare = self.prod_client.get("/products", params={"category": "Skincare", "search": "Vitamin"})
        self.assertEqual(skincare.status_code, 200)
        self.assertTrue(any("Vitamin C" in p["name"] for p in skincare.json()["products"]))

        detail = self.prod_client.get("/products/1")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertIn("ingredients", body)
        self.assertIn("size_volume", body)
        self.assertGreater(body["available_quantity"], 0)

    def test_03_auth_registration_and_rbac(self):
        # Unauthenticated cart access rejected
        self.assertEqual(self.ord_client.get("/cart").status_code, 401)
        # Customer cannot access admin endpoints
        self.assertEqual(
            self.ord_client.get("/admin/orders", headers=self._auth(self.cust_token)).status_code,
            403,
        )
        self.assertEqual(
            self.prod_client.post(
                "/categories", json={"name": "Makeup"}, headers=self._auth(self.cust_token)
            ).status_code,
            403,
        )
        self.assertEqual(
            self.inv_client.post(
                "/inventory/stock-in",
                json={"product_id": 1, "quantity": 5},
                headers=self._auth(self.cust_token),
            ).status_code,
            403,
        )

        # Register new customer
        reg = self.ord_client.post(
            "/auth/register",
            json={
                "full_name": "Meera Kapoor",
                "email": "meera@example.com",
                "password": "Password123",
            },
        )
        self.assertEqual(reg.status_code, 201)
        self.assertEqual(reg.json()["user"]["role"], "customer")

    def test_04_product_crud_and_inventory_init(self):
        create = self.prod_client.post(
            "/products",
            headers=self._auth(self.admin_token),
            json={
                "name": "Niacinamide Pore Clarifying Drops",
                "brand": "GlowLab",
                "description": "10% Niacinamide + Zinc balancing serum.",
                "category_id": 1,
                "price": 24.0,
                "discount_price": 20.0,
                "ingredients": "Aqua, Niacinamide, Zinc PCA",
                "skin_type": "Oily",
                "size_volume": "30 ml",
                "initial_stock": 15,
                "low_stock_threshold": 5,
            },
        )
        self.assertEqual(create.status_code, 201)
        prod_id = create.json()["product"]["id"]

        inv = self.inv_client.get(f"/inventory/{prod_id}")
        self.assertEqual(inv.status_code, 200)
        self.assertEqual(inv.json()["quantity_available"], 15)

        upd = self.prod_client.put(
            f"/products/{prod_id}",
            headers=self._auth(self.admin_token),
            json={"price": 26.0},
        )
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()["product"]["price"], 26.0)

        dele = self.prod_client.delete(f"/products/{prod_id}", headers=self._auth(self.admin_token))
        self.assertEqual(dele.status_code, 200)

    def test_05_inventory_consistency_and_never_negative(self):
        before = self.inv_client.get("/inventory/2").json()["quantity_available"]

        # Stock-in
        sin = self.inv_client.post(
            "/inventory/stock-in",
            headers=self._auth(self.admin_token),
            json={"product_id": 2, "quantity": 5, "reference_note": "Unit test restock"},
        )
        self.assertEqual(sin.status_code, 200)
        self.assertEqual(sin.json()["quantity_available"], before + 5)

        # Excess stock-out rejected (409) and balance unchanged
        excess = self.inv_client.post(
            "/inventory/stock-out",
            headers=self._auth(self.admin_token),
            json={"product_id": 2, "quantity": 9999, "reference_note": "Too much"},
        )
        self.assertEqual(excess.status_code, 409)
        after_excess = self.inv_client.get("/inventory/2").json()["quantity_available"]
        self.assertEqual(after_excess, before + 5)

        # Valid stock-out restores original test baseline
        sout = self.inv_client.post(
            "/inventory/stock-out",
            headers=self._auth(self.admin_token),
            json={"product_id": 2, "quantity": 5, "reference_note": "Revert test restock"},
        )
        self.assertEqual(sout.status_code, 200)
        self.assertEqual(sout.json()["quantity_available"], before)

        # Low-stock alert check (product 2 seeded with 8 <= 10)
        low = self.inv_client.get("/inventory/low-stock", headers=self._auth(self.admin_token))
        self.assertEqual(low.status_code, 200)
        self.assertGreaterEqual(low.json()["count"], 1)

    def test_06_cart_stock_limit_and_checkout_workflow(self):
        # Product 1 initial stock
        stock_before = self.inv_client.get("/inventory/1").json()["quantity_available"]

        # Exceeding available stock in cart must fail
        over = self.ord_client.post(
            "/cart/items",
            headers=self._auth(self.cust_token),
            json={"product_id": 1, "quantity": 50},
        )
        # Note: Pydantic caps single request at 50; if stock_before < 50 it returns 400
        if stock_before < 50:
            self.assertEqual(over.status_code, 400)

        # Add 2 units of product 1
        added = self.ord_client.post(
            "/cart/items",
            headers=self._auth(self.cust_token),
            json={"product_id": 1, "quantity": 2},
        )
        self.assertEqual(added.status_code, 200)
        self.assertEqual(added.json()["total_quantity"], 2)

        # Checkout using COD
        co = self.ord_client.post(
            "/orders/checkout",
            headers=self._auth(self.cust_token),
            json={"shipping_address": "101 Lotus Lane, Raipur, CG 492001", "payment_method": "COD"},
        )
        self.assertEqual(co.status_code, 201)
        order = co.json()["order"]
        self.assertTrue(order["order_number"].startswith("GC-"))
        self.assertEqual(order["status"], "Confirmed")

        # Stock must decrease accurately
        stock_after = self.inv_client.get("/inventory/1").json()["quantity_available"]
        self.assertEqual(stock_after, stock_before - 2)

        # Cart must be empty after checkout
        cart_after = self.ord_client.get("/cart", headers=self._auth(self.cust_token)).json()
        self.assertEqual(cart_after["item_count"], 0)

        # Order appears in customer order history
        history = self.ord_client.get("/orders", headers=self._auth(self.cust_token)).json()
        self.assertTrue(any(o["order_number"] == order["order_number"] for o in history["orders"]))

        # Admin cancels order -> stock is restored
        cancel = self.ord_client.patch(
            f"/admin/orders/{order['id']}/status",
            headers=self._auth(self.admin_token),
            json={"status": "Cancelled"},
        )
        self.assertEqual(cancel.status_code, 200)
        stock_restored = self.inv_client.get("/inventory/1").json()["quantity_available"]
        self.assertEqual(stock_restored, stock_before)


if __name__ == "__main__":
    unittest.main()
