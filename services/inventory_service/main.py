"""
GlowCart Inventory Service (Port 8002)
Owns tables: inventory, inventory_transactions
Responsibilities: stock tracking, stock-in/out, low-stock alerts, atomic deduction.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from shared.auth import get_current_user, require_admin
from shared.db import db_session, db_transaction, is_postgres
from shared.metrics import setup_metrics
from shared.seed import seed_initial_data

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL", "http://127.0.0.1:8001")
INTERNAL_SERVICE_KEY = os.getenv("INTERNAL_SERVICE_KEY", "glowcart-internal-key")

_custom_product_transport: Optional[httpx.BaseTransport] = None


def _get_product_client() -> httpx.Client:
    if _custom_product_transport is not None:
        return httpx.Client(transport=_custom_product_transport, base_url=PRODUCT_SERVICE_URL, timeout=5.0)
    return httpx.Client(base_url=PRODUCT_SERVICE_URL, timeout=3.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed_initial_data()
    yield


app = FastAPI(
    title="GlowCart - Inventory Service",
    description="Cloud-native microservice for stock tracking, stock-in/out, and low-stock alerts.",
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
setup_metrics(app, "inventory-service")


class StockAdjustRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    reference_note: str = Field(default="", max_length=255)


class InventoryInitRequest(BaseModel):
    product_id: int = Field(gt=0)
    quantity_available: int = Field(ge=0, default=0)
    low_stock_threshold: int = Field(ge=0, default=10)


class StockLineItem(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class StockBatchRequest(BaseModel):
    items: List[StockLineItem] = Field(min_length=1)
    reference_note: str = Field(default="", max_length=255)


def _fetch_product_metadata_map() -> Dict[int, Dict[str, Any]]:
    """Fetch product names/categories from Product Service over REST with graceful fallback."""
    try:
        with _get_product_client() as client:
            resp = client.get("/products", params={"include_stock": "false"})
            if resp.status_code == 200:
                items = resp.json().get("products", [])
                return {int(p["id"]): p for p in items}
    except Exception:
        pass
    return {}


def _require_admin_or_internal(
    x_internal_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
):
    if x_internal_key and x_internal_key == INTERNAL_SERVICE_KEY:
        return {"role": "internal"}
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    from shared.auth import decode_access_token

    claims = decode_access_token(authorization.split(" ", 1)[1].strip())
    if claims.get("role") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator privileges required.")
    return claims


def _format_inventory_row(row: Dict[str, Any], meta_map: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    meta = meta_map.get(int(row["product_id"]), {})
    qty = int(row["quantity_available"])
    threshold = int(row["low_stock_threshold"])
    return {
        "id": row["id"],
        "product_id": row["product_id"],
        "product_name": meta.get("name", f"Product #{row['product_id']}"),
        "brand": meta.get("brand", ""),
        "category_name": meta.get("category_name", ""),
        "quantity_available": qty,
        "low_stock_threshold": threshold,
        "is_low_stock": qty <= threshold,
        "is_out_of_stock": qty == 0,
        "updated_at": str(row["updated_at"]),
    }


@app.get("/health")
def health():
    return {"status": "healthy", "service": "inventory-service"}


@app.get("/inventory")
def list_inventory():
    with db_session() as db:
        rows = db.query_all(
            "SELECT id, product_id, quantity_available, low_stock_threshold, updated_at FROM inventory ORDER BY product_id ASC"
        )
    meta_map = _fetch_product_metadata_map()
    enriched = [_format_inventory_row(r, meta_map) for r in rows]
    total_stock = sum(r["quantity_available"] for r in enriched)
    low_stock_count = sum(1 for r in enriched if r["is_low_stock"])
    return {
        "total_items": len(enriched),
        "total_available_stock": total_stock,
        "low_stock_count": low_stock_count,
        "inventory": enriched,
    }


@app.get("/inventory/low-stock")
def list_low_stock(_admin: Dict[str, Any] = Depends(require_admin)):
    with db_session() as db:
        rows = db.query_all(
            """
            SELECT id, product_id, quantity_available, low_stock_threshold, updated_at
            FROM inventory
            WHERE quantity_available <= low_stock_threshold
            ORDER BY quantity_available ASC, product_id ASC
            """
        )
    meta_map = _fetch_product_metadata_map()
    items = [_format_inventory_row(r, meta_map) for r in rows]
    return {"count": len(items), "low_stock_items": items}


@app.get("/inventory/transactions")
def list_transactions(
    product_id: Optional[int] = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    _admin: Dict[str, Any] = Depends(require_admin),
):
    with db_session() as db:
        if product_id is not None:
            rows = db.query_all(
                """
                SELECT id, product_id, change_type, quantity_change, balance_after, reference_note, created_at
                FROM inventory_transactions
                WHERE product_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (product_id, limit),
            )
        else:
            rows = db.query_all(
                """
                SELECT id, product_id, change_type, quantity_change, balance_after, reference_note, created_at
                FROM inventory_transactions
                ORDER BY id DESC
                LIMIT ?
                """,
                (limit,),
            )
    meta_map = _fetch_product_metadata_map()
    for r in rows:
        r["product_name"] = meta_map.get(int(r["product_id"]), {}).get("name", f"Product #{r['product_id']}")
        r["created_at"] = str(r["created_at"])
    return {"count": len(rows), "transactions": rows}


@app.get("/inventory/{product_id}")
def get_product_inventory(product_id: int):
    with db_session() as db:
        row = db.query_one(
            "SELECT id, product_id, quantity_available, low_stock_threshold, updated_at FROM inventory WHERE product_id = ?",
            (product_id,),
        )
    if not row:
        raise HTTPException(status_code=404, detail="Inventory record not found for product")
    qty = int(row["quantity_available"])
    threshold = int(row["low_stock_threshold"])
    return {
        "product_id": row["product_id"],
        "quantity_available": qty,
        "low_stock_threshold": threshold,
        "is_low_stock": qty <= threshold,
        "is_out_of_stock": qty == 0,
        "updated_at": str(row["updated_at"]),
    }


@app.post("/inventory/init", status_code=status.HTTP_201_CREATED)
def init_inventory(payload: InventoryInitRequest, _auth=Depends(_require_admin_or_internal)):
    with db_transaction() as db:
        existing = db.query_one("SELECT id FROM inventory WHERE product_id = ?", (payload.product_id,))
        if existing:
            db.execute(
                "UPDATE inventory SET quantity_available = ?, low_stock_threshold = ?, updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
                (payload.quantity_available, payload.low_stock_threshold, payload.product_id),
            )
        else:
            db.execute_insert(
                "INSERT INTO inventory (product_id, quantity_available, low_stock_threshold) VALUES (?, ?, ?)",
                (payload.product_id, payload.quantity_available, payload.low_stock_threshold),
            )
        db.execute_insert(
            """
            INSERT INTO inventory_transactions (product_id, change_type, quantity_change, balance_after, reference_note)
            VALUES (?, 'INITIAL', ?, ?, ?)
            """,
            (payload.product_id, payload.quantity_available, payload.quantity_available, "Product inventory initialized"),
        )
    return {"message": "Inventory initialized", "product_id": payload.product_id, "quantity_available": payload.quantity_available}


@app.post("/inventory/stock-in")
def stock_in(payload: StockAdjustRequest, _admin: Dict[str, Any] = Depends(require_admin)):
    with db_transaction() as db:
        row = db.query_one(
            "SELECT id, quantity_available, low_stock_threshold FROM inventory WHERE product_id = ?",
            (payload.product_id,),
        )
        if not row:
            db.execute_insert(
                "INSERT INTO inventory (product_id, quantity_available, low_stock_threshold) VALUES (?, ?, 10)",
                (payload.product_id, payload.quantity),
            )
            new_balance = payload.quantity
            threshold = 10
        else:
            new_balance = int(row["quantity_available"]) + payload.quantity
            threshold = int(row["low_stock_threshold"])
            db.execute(
                "UPDATE inventory SET quantity_available = ?, updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
                (new_balance, payload.product_id),
            )
        db.execute_insert(
            """
            INSERT INTO inventory_transactions (product_id, change_type, quantity_change, balance_after, reference_note)
            VALUES (?, 'STOCK_IN', ?, ?, ?)
            """,
            (payload.product_id, payload.quantity, new_balance, payload.reference_note or "Admin stock-in"),
        )
    return {
        "message": "Stock added successfully",
        "product_id": payload.product_id,
        "quantity_available": new_balance,
        "low_stock_threshold": threshold,
        "is_low_stock": new_balance <= threshold,
    }


@app.post("/inventory/stock-out")
def stock_out(payload: StockAdjustRequest, _admin: Dict[str, Any] = Depends(require_admin)):
    with db_transaction() as db:
        lock_clause = " FOR UPDATE" if is_postgres() else ""
        row = db.query_one(
            f"SELECT id, quantity_available, low_stock_threshold FROM inventory WHERE product_id = ?{lock_clause}",
            (payload.product_id,),
        )
        if not row:
            raise HTTPException(status_code=404, detail="Inventory record not found")
        current = int(row["quantity_available"])
        if current < payload.quantity:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Cannot remove {payload.quantity} units; only {current} units available.",
            )
        new_balance = current - payload.quantity
        threshold = int(row["low_stock_threshold"])
        db.execute(
            "UPDATE inventory SET quantity_available = ?, updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
            (new_balance, payload.product_id),
        )
        db.execute_insert(
            """
            INSERT INTO inventory_transactions (product_id, change_type, quantity_change, balance_after, reference_note)
            VALUES (?, 'STOCK_OUT', ?, ?, ?)
            """,
            (payload.product_id, -payload.quantity, new_balance, payload.reference_note or "Admin stock-out"),
        )
    return {
        "message": "Stock removed successfully",
        "product_id": payload.product_id,
        "quantity_available": new_balance,
        "low_stock_threshold": threshold,
        "is_low_stock": new_balance <= threshold,
    }


@app.post("/inventory/check-availability")
def check_availability(payload: StockBatchRequest):
    results = []
    all_ok = True
    with db_session() as db:
        for item in payload.items:
            row = db.query_one(
                "SELECT quantity_available FROM inventory WHERE product_id = ?",
                (item.product_id,),
            )
            avail = int(row["quantity_available"]) if row else 0
            ok = avail >= item.quantity
            if not ok:
                all_ok = False
            results.append(
                {
                    "product_id": item.product_id,
                    "requested": item.quantity,
                    "available": avail,
                    "sufficient": ok,
                }
            )
    return {"available": all_ok, "items": results}


@app.post("/inventory/deduct")
def deduct_stock(
    payload: StockBatchRequest,
    x_internal_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
):
    if x_internal_key != INTERNAL_SERVICE_KEY:
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(status_code=401, detail="Authentication required for stock deduction")
        get_current_user_token = authorization.split(" ", 1)[1].strip()
        from shared.auth import decode_access_token

        decode_access_token(get_current_user_token)

    aggregated: Dict[int, int] = {}
    for item in payload.items:
        aggregated[item.product_id] = aggregated.get(item.product_id, 0) + item.quantity

    with db_transaction() as db:
        lock_clause = " FOR UPDATE" if is_postgres() else ""
        updated_balances = []
        for product_id in sorted(aggregated.keys()):
            qty_needed = aggregated[product_id]
            row = db.query_one(
                f"SELECT quantity_available FROM inventory WHERE product_id = ?{lock_clause}",
                (product_id,),
            )
            if not row:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Inventory record missing for product {product_id}.",
                )
            current = int(row["quantity_available"])
            if current < qty_needed:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Insufficient stock for product {product_id}: requested {qty_needed}, available {current}.",
                )
            new_balance = current - qty_needed
            db.execute(
                "UPDATE inventory SET quantity_available = ?, updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
                (new_balance, product_id),
            )
            db.execute_insert(
                """
                INSERT INTO inventory_transactions (product_id, change_type, quantity_change, balance_after, reference_note)
                VALUES (?, 'ORDER_DEDUCTION', ?, ?, ?)
                """,
                (product_id, -qty_needed, new_balance, payload.reference_note or "Order checkout deduction"),
            )
            updated_balances.append({"product_id": product_id, "quantity_available": new_balance})
    return {"message": "Stock deducted", "updated": updated_balances}


@app.post("/inventory/restore")
def restore_stock(payload: StockBatchRequest, _auth=Depends(_require_admin_or_internal)):
    aggregated: Dict[int, int] = {}
    for item in payload.items:
        aggregated[item.product_id] = aggregated.get(item.product_id, 0) + item.quantity

    with db_transaction() as db:
        lock_clause = " FOR UPDATE" if is_postgres() else ""
        for product_id in sorted(aggregated.keys()):
            qty = aggregated[product_id]
            row = db.query_one(
                f"SELECT quantity_available FROM inventory WHERE product_id = ?{lock_clause}",
                (product_id,),
            )
            if not row:
                continue
            new_balance = int(row["quantity_available"]) + qty
            db.execute(
                "UPDATE inventory SET quantity_available = ?, updated_at = CURRENT_TIMESTAMP WHERE product_id = ?",
                (new_balance, product_id),
            )
            db.execute_insert(
                """
                INSERT INTO inventory_transactions (product_id, change_type, quantity_change, balance_after, reference_note)
                VALUES (?, 'ORDER_RESTORE', ?, ?, ?)
                """,
                (product_id, qty, new_balance, payload.reference_note or "Order rollback/cancellation restore"),
            )
    return {"message": "Stock restored"}
