"""
GlowCart Order Service (Port 8003)
Owns tables: users, carts, cart_items, orders, order_items
Responsibilities: customer/admin authentication, shopping cart, checkout, order management.
"""

from __future__ import annotations

import os
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from shared.auth import create_access_token, get_current_user, hash_password, require_admin, verify_password
from shared.db import db_session, db_transaction
from shared.metrics import setup_metrics
from shared.seed import seed_initial_data

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://127.0.0.1:8001")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8002")
INTERNAL_SERVICE_KEY = os.getenv("INTERNAL_SERVICE_KEY", "glowcart-internal-key")

# Optional custom transport hooks for in-process integration testing
_custom_product_transport: Optional[httpx.BaseTransport] = None
_custom_inventory_transport: Optional[httpx.BaseTransport] = None


def _get_product_client() -> httpx.Client:
    if _custom_product_transport is not None:
        return httpx.Client(transport=_custom_product_transport, base_url=PRODUCT_SERVICE_URL, timeout=5.0)
    return httpx.Client(base_url=PRODUCT_SERVICE_URL, timeout=4.0)


def _get_inventory_client() -> httpx.Client:
    if _custom_inventory_transport is not None:
        return httpx.Client(transport=_custom_inventory_transport, base_url=INVENTORY_SERVICE_URL, timeout=5.0)
    return httpx.Client(base_url=INVENTORY_SERVICE_URL, timeout=4.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed_initial_data()
    yield


app = FastAPI(
    title="GlowCart - Order Service",
    description="Cloud-native microservice for auth/RBAC, shopping cart, checkout, and order management.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
setup_metrics(app, "order-service")


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=180)
    password: str = Field(min_length=6, max_length=128)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=180)
    password: str = Field(min_length=1, max_length=128)


class CartItemAddRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=50)


class CartItemUpdateRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CheckoutRequest(BaseModel):
    shipping_address: str = Field(min_length=8, max_length=500)
    payment_method: Literal["COD", "SIMULATED_CARD"] = "COD"
    card_last4: Optional[str] = Field(default=None, max_length=4)


class OrderStatusUpdateRequest(BaseModel):
    status: Literal["Pending", "Confirmed", "Packed", "Shipped", "Delivered", "Cancelled"]


def _get_or_create_cart_id(db, user_id: int) -> int:
    cart = db.query_one("SELECT id FROM carts WHERE user_id = ?", (user_id,))
    if cart:
        return int(cart["id"])
    return db.execute_insert("INSERT INTO carts (user_id) VALUES (?)", (user_id,))


def _fetch_product(product_id: int) -> Dict[str, Any]:
    try:
        with _get_product_client() as client:
            resp = client.get(f"/products/{product_id}")
            if resp.status_code == 404:
                raise HTTPException(status_code=404, detail=f"Product {product_id} not found")
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail="Product Service unavailable")
            return resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Failed to contact Product Service: {exc}") from exc


def _fetch_available_stock(product_id: int) -> int:
    try:
        with _get_inventory_client() as client:
            resp = client.get(f"/inventory/{product_id}")
            if resp.status_code == 404:
                return 0
            if resp.status_code == 200:
                return int(resp.json().get("quantity_available", 0))
    except Exception:
        pass
    raise HTTPException(status_code=503, detail="Inventory Service unavailable")


def _build_cart_response(user_id: int) -> Dict[str, Any]:
    with db_transaction() as db:
        cart_id = _get_or_create_cart_id(db, user_id)
        rows = db.query_all(
            "SELECT product_id, quantity FROM cart_items WHERE cart_id = ? ORDER BY id ASC",
            (cart_id,),
        )

    items = []
    subtotal = 0.0
    total_qty = 0
    for r in rows:
        pid = int(r["product_id"])
        qty = int(r["quantity"])
        try:
            product = _fetch_product(pid)
        except HTTPException:
            continue
        unit_price = float(product["effective_price"])
        line_total = round(unit_price * qty, 2)
        subtotal = round(subtotal + line_total, 2)
        total_qty += qty
        items.append(
            {
                "product_id": pid,
                "name": product["name"],
                "brand": product["brand"],
                "image_url": product["image_url"],
                "size_volume": product["size_volume"],
                "unit_price": unit_price,
                "quantity": qty,
                "available_quantity": int(product.get("available_quantity", 0)),
                "line_total": line_total,
            }
        )

    return {
        "user_id": user_id,
        "item_count": len(items),
        "total_quantity": total_qty,
        "subtotal": subtotal,
        "total": subtotal,
        "items": items,
    }


@app.get("/health")
def health():
    return {"status": "healthy", "service": "order-service"}


# ---------------- Authentication & RBAC ----------------


@app.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest):
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=422, detail="Please enter a valid email address.")

    with db_transaction() as db:
        existing = db.query_one("SELECT id FROM users WHERE LOWER(email) = ?", (email,))
        if existing:
            raise HTTPException(status_code=409, detail="An account with this email already exists.")
        user_id = db.execute_insert(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, 'customer')",
            (payload.full_name.strip(), email, hash_password(payload.password)),
        )
        db.execute_insert("INSERT INTO carts (user_id) VALUES (?)", (user_id,))

    token = create_access_token(user_id=user_id, email=email, role="customer", full_name=payload.full_name.strip())
    return {
        "message": "Registration successful",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user_id,
            "full_name": payload.full_name.strip(),
            "email": email,
            "role": "customer",
        },
    }


@app.post("/auth/login")
def login(payload: LoginRequest):
    email = payload.email.strip().lower()
    with db_session() as db:
        user = db.query_one(
            "SELECT id, full_name, email, password_hash, role FROM users WHERE LOWER(email) = ?",
            (email,),
        )
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token = create_access_token(
        user_id=int(user["id"]),
        email=user["email"],
        role=user["role"],
        full_name=user["full_name"],
    )
    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user["id"],
            "full_name": user["full_name"],
            "email": user["email"],
            "role": user["role"],
        },
    }


@app.get("/auth/me")
def me(user: Dict[str, Any] = Depends(get_current_user)):
    return {
        "id": int(user["user_id"]),
        "email": user["email"],
        "full_name": user["full_name"],
        "role": user["role"],
    }


# ---------------- Shopping Cart ----------------


@app.get("/cart")
def get_cart(user: Dict[str, Any] = Depends(get_current_user)):
    return _build_cart_response(int(user["user_id"]))


@app.post("/cart/items")
def add_to_cart(payload: CartItemAddRequest, user: Dict[str, Any] = Depends(get_current_user)):
    user_id = int(user["user_id"])
    product = _fetch_product(payload.product_id)
    available = _fetch_available_stock(payload.product_id)
    if available <= 0:
        raise HTTPException(status_code=400, detail=f"'{product['name']}' is currently out of stock.")

    with db_transaction() as db:
        cart_id = _get_or_create_cart_id(db, user_id)
        existing = db.query_one(
            "SELECT id, quantity FROM cart_items WHERE cart_id = ? AND product_id = ?",
            (cart_id, payload.product_id),
        )
        new_qty = payload.quantity + (int(existing["quantity"]) if existing else 0)
        if new_qty > available:
            raise HTTPException(
                status_code=400,
                detail=f"Cannot add {new_qty} units of '{product['name']}'; only {available} available in stock.",
            )
        if existing:
            db.execute(
                "UPDATE cart_items SET quantity = ? WHERE id = ?",
                (new_qty, existing["id"]),
            )
        else:
            db.execute_insert(
                "INSERT INTO cart_items (cart_id, product_id, quantity) VALUES (?, ?, ?)",
                (cart_id, payload.product_id, new_qty),
            )
        db.execute("UPDATE carts SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (cart_id,))

    return _build_cart_response(user_id)


@app.put("/cart/items/{product_id}")
def update_cart_item(
    product_id: int,
    payload: CartItemUpdateRequest,
    user: Dict[str, Any] = Depends(get_current_user),
):
    user_id = int(user["user_id"])
    if payload.quantity == 0:
        return remove_cart_item(product_id, user)

    available = _fetch_available_stock(product_id)
    if payload.quantity > available:
        raise HTTPException(
            status_code=400,
            detail=f"Requested quantity ({payload.quantity}) exceeds available stock ({available}).",
        )

    with db_transaction() as db:
        cart_id = _get_or_create_cart_id(db, user_id)
        updated = db.execute(
            "UPDATE cart_items SET quantity = ? WHERE cart_id = ? AND product_id = ?",
            (payload.quantity, cart_id, product_id),
        )
        if updated == 0:
            raise HTTPException(status_code=404, detail="Product not found in cart.")
        db.execute("UPDATE carts SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (cart_id,))

    return _build_cart_response(user_id)


@app.delete("/cart/items/{product_id}")
def remove_cart_item(product_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    user_id = int(user["user_id"])
    with db_transaction() as db:
        cart_id = _get_or_create_cart_id(db, user_id)
        db.execute(
            "DELETE FROM cart_items WHERE cart_id = ? AND product_id = ?",
            (cart_id, product_id),
        )
    return _build_cart_response(user_id)


@app.delete("/cart")
def clear_cart(user: Dict[str, Any] = Depends(get_current_user)):
    user_id = int(user["user_id"])
    with db_transaction() as db:
        cart_id = _get_or_create_cart_id(db, user_id)
        db.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart_id,))
    return _build_cart_response(user_id)


# ---------------- Checkout & Order Management ----------------


@app.post("/orders/checkout", status_code=status.HTTP_201_CREATED)
def checkout(payload: CheckoutRequest, user: Dict[str, Any] = Depends(get_current_user)):
    user_id = int(user["user_id"])
    with db_session() as db:
        cart = db.query_one("SELECT id FROM carts WHERE user_id = ?", (user_id,))
        if not cart:
            raise HTTPException(status_code=400, detail="Your shopping cart is empty.")
        cart_items = db.query_all(
            "SELECT product_id, quantity FROM cart_items WHERE cart_id = ? ORDER BY id ASC",
            (cart["id"],),
        )

    if not cart_items:
        raise HTTPException(status_code=400, detail="Your shopping cart is empty.")

    order_lines = []
    deduct_payload = []
    total_amount = 0.0
    for item in cart_items:
        pid = int(item["product_id"])
        qty = int(item["quantity"])
        product = _fetch_product(pid)
        unit_price = float(product["effective_price"])
        line_total = round(unit_price * qty, 2)
        total_amount = round(total_amount + line_total, 2)
        order_lines.append(
            {
                "product_id": pid,
                "product_name": product["name"],
                "quantity": qty,
                "unit_price": unit_price,
                "line_total": line_total,
            }
        )
        deduct_payload.append({"product_id": pid, "quantity": qty})

    order_number = f"GC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    # 1. Atomically deduct stock from Inventory Service
    try:
        with _get_inventory_client() as client:
            deduct_resp = client.post(
                "/inventory/deduct",
                json={"items": deduct_payload, "reference_note": f"Order {order_number}"},
                headers={"X-Internal-Key": INTERNAL_SERVICE_KEY},
            )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Inventory Service unreachable: {exc}") from exc

    if deduct_resp.status_code == 409:
        detail = deduct_resp.json().get("detail", "Insufficient stock for one or more items.")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
    if deduct_resp.status_code != 200:
        raise HTTPException(status_code=502, detail="Failed to reserve inventory for checkout.")

    payment_status = "Paid (Simulated)" if payload.payment_method == "SIMULATED_CARD" else "Pending on Delivery"

    # 2. Persist order & clear cart (with compensating inventory restore on failure)
    try:
        with db_transaction() as db:
            order_id = db.execute_insert(
                """
                INSERT INTO orders (order_number, user_id, status, payment_method, payment_status, total_amount, shipping_address)
                VALUES (?, ?, 'Confirmed', ?, ?, ?, ?)
                """,
                (
                    order_number,
                    user_id,
                    payload.payment_method,
                    payment_status,
                    total_amount,
                    payload.shipping_address.strip(),
                ),
            )
            for line in order_lines:
                db.execute_insert(
                    """
                    INSERT INTO order_items (order_id, product_id, product_name, quantity, unit_price, line_total)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        order_id,
                        line["product_id"],
                        line["product_name"],
                        line["quantity"],
                        line["unit_price"],
                        line["line_total"],
                    ),
                )
            db.execute("DELETE FROM cart_items WHERE cart_id = ?", (cart["id"],))
            created = db.query_one("SELECT * FROM orders WHERE id = ?", (order_id,))
    except Exception as exc:
        try:
            with _get_inventory_client() as client:
                client.post(
                    "/inventory/restore",
                    json={"items": deduct_payload, "reference_note": f"Rollback failed order {order_number}"},
                    headers={"X-Internal-Key": INTERNAL_SERVICE_KEY},
                )
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=f"Order creation failed: {exc}") from exc

    return {
        "message": "Order placed successfully!",
        "order": {
            "id": created["id"],
            "order_number": created["order_number"],
            "status": created["status"],
            "payment_method": created["payment_method"],
            "payment_status": created["payment_status"],
            "total_amount": float(created["total_amount"]),
            "shipping_address": created["shipping_address"],
            "created_at": str(created["created_at"]),
            "items": order_lines,
        },
    }


def _attach_order_items(db, orders: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for o in orders:
        o["total_amount"] = float(o["total_amount"])
        o["created_at"] = str(o["created_at"])
        items = db.query_all(
            "SELECT product_id, product_name, quantity, unit_price, line_total FROM order_items WHERE order_id = ? ORDER BY id ASC",
            (o["id"],),
        )
        for it in items:
            it["unit_price"] = float(it["unit_price"])
            it["line_total"] = float(it["line_total"])
        o["items"] = items
    return orders


@app.get("/orders")
def list_my_orders(user: Dict[str, Any] = Depends(get_current_user)):
    user_id = int(user["user_id"])
    with db_session() as db:
        orders = db.query_all(
            "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        )
        orders = _attach_order_items(db, orders)
    return {"total_orders": len(orders), "orders": orders}


@app.get("/orders/{order_id}")
def get_order_detail(order_id: int, user: Dict[str, Any] = Depends(get_current_user)):
    with db_session() as db:
        order = db.query_one(
            """
            SELECT o.*, u.full_name AS customer_name, u.email AS customer_email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE o.id = ?
            """,
            (order_id,),
        )
        if not order:
            raise HTTPException(status_code=404, detail="Order not found")
        if user.get("role") != "admin" and int(order["user_id"]) != int(user["user_id"]):
            raise HTTPException(status_code=403, detail="Access denied.")
        enriched = _attach_order_items(db, [order])[0]
    return enriched


@app.get("/admin/orders")
def admin_list_orders(_admin: Dict[str, Any] = Depends(require_admin)):
    with db_session() as db:
        orders = db.query_all(
            """
            SELECT o.*, u.full_name AS customer_name, u.email AS customer_email
            FROM orders o
            JOIN users u ON u.id = o.user_id
            ORDER BY o.id DESC
            """
        )
        orders = _attach_order_items(db, orders)

    non_cancelled = [o for o in orders if o["status"] != "Cancelled"]
    total_sales_value = round(sum(float(o["total_amount"]) for o in non_cancelled), 2)
    status_counts: Dict[str, int] = {}
    for o in orders:
        status_counts[o["status"]] = status_counts.get(o["status"], 0) + 1

    return {
        "total_orders": len(orders),
        "total_sales_value": total_sales_value,
        "status_breakdown": status_counts,
        "orders": orders,
    }


@app.patch("/admin/orders/{order_id}/status")
def admin_update_order_status(
    order_id: int,
    payload: OrderStatusUpdateRequest,
    _admin: Dict[str, Any] = Depends(require_admin),
):
    with db_transaction() as db:
        existing = db.query_one("SELECT * FROM orders WHERE id = ?", (order_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Order not found")
        prev_status = existing["status"]
        db.execute("UPDATE orders SET status = ? WHERE id = ?", (payload.status, order_id))
        items = db.query_all(
            "SELECT product_id, quantity FROM order_items WHERE order_id = ?", (order_id,)
        )
        updated = db.query_one("SELECT * FROM orders WHERE id = ?", (order_id,))
        updated["total_amount"] = float(updated["total_amount"])
        updated["created_at"] = str(updated["created_at"])

    # Restore inventory if an active order is cancelled
    if payload.status == "Cancelled" and prev_status != "Cancelled" and items:
        try:
            with _get_inventory_client() as client:
                client.post(
                    "/inventory/restore",
                    json={
                        "items": [{"product_id": int(i["product_id"]), "quantity": int(i["quantity"])} for i in items],
                        "reference_note": f"Cancelled order {existing['order_number']}",
                    },
                    headers={"X-Internal-Key": INTERNAL_SERVICE_KEY},
                )
        except Exception:
            pass

    return {"message": "Order status updated", "order": updated}
