"""
Locust stress-testing script for GlowCart.
Run with:
  locust -f load_testing/locustfile.py --host=http://localhost:3000
"""

from __future__ import annotations

import random
from locust import HttpUser, between, task


class GlowCartShopper(HttpUser):
    wait_time = between(0.5, 2.0)

    def on_start(self):
        resp = self.client.post(
            "/api/orders/auth/login",
            json={"email": "ananya@glowcart.com", "password": "Glow@123"},
        )
        if resp.status_code == 200:
            self.token = resp.json().get("access_token", "")
        else:
            self.token = ""

    @task(5)
    def browse_products(self):
        self.client.get("/api/products/products")

    @task(3)
    def filter_skincare(self):
        self.client.get("/api/products/products?category=Skincare")

    @task(2)
    def view_product_detail(self):
        pid = random.randint(1, 12)
        self.client.get(f"/api/products/products/{pid}")

    @task(2)
    def check_inventory(self):
        self.client.get("/api/inventory/inventory")

    @task(1)
    def view_cart_and_orders(self):
        if not self.token:
            return
        headers = {"Authorization": f"Bearer {self.token}"}
        self.client.get("/api/orders/cart", headers=headers)
        self.client.get("/api/orders/orders", headers=headers)
