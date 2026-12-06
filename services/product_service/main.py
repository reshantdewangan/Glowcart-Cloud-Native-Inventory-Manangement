"""
GlowCart Product Service (Port 8001)
Owns tables: categories, products
Responsibilities: product CRUD, category management, search/filtering, product details.
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from shared.auth import require_admin
from shared.db import db_session, db_transaction
from shared.metrics import setup_metrics
from shared.seed import seed_initial_data

INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://127.0.0.1:8002")
INTERNAL_SERVICE_KEY = os.getenv("INTERNAL_SERVICE_KEY", "glowcart-internal-key")

# Optional custom transport hook for in-process integration testing
_custom_inventory_transport: Optional[httpx.BaseTransport] = None


def _get_inventory_client() -> httpx.Client:
    if _custom_inventory_transport is not None:
        return httpx.Client(transport=_custom_inventory_transport, base_url=INVENTORY_SERVICE_URL, timeout=5.0)
    return httpx.Client(base_url=INVENTORY_SERVICE_URL, timeout=3.0)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    seed_initial_data()
    yield


app = FastAPI(
    title="GlowCart - Product Service",
    description="Cloud-native microservice for cosmetics catalog, categories, search, and filtering.",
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
setup_metrics(app, "product-service")


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)


class ProductCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    brand: str = Field(min_length=1, max_length=120)
    description: str = Field(min_length=3)
    category_id: int = Field(gt=0)
    price: float = Field(gt=0)
    discount_price: Optional[float] = Field(default=None, gt=0)
    ingredients: str = Field(min_length=2)
    skin_type: str = Field(default="All Skin Types", max_length=80)
    size_volume: str = Field(min_length=1, max_length=50)
    image_url: str = Field(default="/assets/images/vitamin-c-serum.svg")
    initial_stock: int = Field(default=20, ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)


class ProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    brand: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, min_length=3)
    category_id: Optional[int] = Field(default=None, gt=0)
    price: Optional[float] = Field(default=None, gt=0)
    discount_price: Optional[float] = Field(default=None)
    ingredients: Optional[str] = Field(default=None, min_length=2)
    skin_type: Optional[str] = Field(default=None, max_length=80)
    size_volume: Optional[str] = Field(default=None, max_length=50)
    image_url: Optional[str] = None
    is_active: Optional[bool] = None


def _fetch_stock_map() -> Dict[int, Dict[str, Any]]:
    try:
        with _get_inventory_client() as client:
            resp = client.get("/inventory")
            if resp.status_code == 200:
                return {int(item["product_id"]): item for item in resp.json().get("inventory", [])}
    except Exception:
        pass
    return {}


def _fetch_single_stock(product_id: int) -> Dict[str, Any]:
    try:
        with _get_inventory_client() as client:
            resp = client.get(f"/inventory/{product_id}")
            if resp.status_code == 200:
                return resp.json()
    except Exception:
        pass
    return {"quantity_available": 0, "low_stock_threshold": 10, "is_low_stock": True, "is_out_of_stock": True}


def _enrich_product(row: Dict[str, Any], stock_info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    stock_info = stock_info or {}
    qty = int(stock_info.get("quantity_available", 0))
    threshold = int(stock_info.get("low_stock_threshold", 10))
    effective_price = row["discount_price"] if row["discount_price"] is not None else row["price"]
    return {
        "id": row["id"],
        "name": row["name"],
        "brand": row["brand"],
        "description": row["description"],
        "category_id": row["category_id"],
        "category_name": row.get("category_name", ""),
        "price": float(row["price"]),
        "discount_price": float(row["discount_price"]) if row["discount_price"] is not None else None,
        "effective_price": float(effective_price),
        "ingredients": row["ingredients"],
        "skin_type": row["skin_type"],
        "size_volume": row["size_volume"],
        "image_url": row["image_url"],
        "is_active": bool(row["is_active"]),
        "available_quantity": qty,
        "low_stock_threshold": threshold,
        "is_low_stock": qty <= threshold,
        "in_stock": qty > 0,
        "created_at": str(row["created_at"]),
    }


@app.get("/health")
def health():
    return {"status": "healthy", "service": "product-service"}


@app.get("/categories")
def list_categories():
    with db_session() as db:
        rows = db.query_all(
            """
            SELECT c.id, c.name, c.description, c.created_at, COUNT(p.id) AS product_count
            FROM categories c
            LEFT JOIN products p ON p.category_id = c.id AND p.is_active = ?
            GROUP BY c.id, c.name, c.description, c.created_at
            ORDER BY c.id ASC
            """,
            (True if os.getenv("DATABASE_URL", "").startswith("postgres") else 1,),
        )
    for r in rows:
        r["created_at"] = str(r["created_at"])
    return {"categories": rows}


@app.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(payload: CategoryCreate, _admin: Dict[str, Any] = Depends(require_admin)):
    with db_transaction() as db:
        existing = db.query_one("SELECT id FROM categories WHERE LOWER(name) = LOWER(?)", (payload.name.strip(),))
        if existing:
            raise HTTPException(status_code=409, detail="Category already exists.")
        cat_id = db.execute_insert(
            "INSERT INTO categories (name, description) VALUES (?, ?)",
            (payload.name.strip(), payload.description.strip()),
        )
        row = db.query_one("SELECT id, name, description, created_at FROM categories WHERE id = ?", (cat_id,))
    row["created_at"] = str(row["created_at"])
    return {"message": "Category created", "category": row}


@app.delete("/categories/{category_id}")
def delete_category(category_id: int, _admin: Dict[str, Any] = Depends(require_admin)):
    with db_transaction() as db:
        used = db.query_one("SELECT COUNT(*) AS cnt FROM products WHERE category_id = ?", (category_id,))
        if used and int(used["cnt"]) > 0:
            raise HTTPException(
                status_code=409,
                detail="Cannot delete category that still has products assigned.",
            )
        deleted = db.execute("DELETE FROM categories WHERE id = ?", (category_id,))
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Category not found")
    return {"message": "Category deleted"}


@app.get("/products")
def list_products(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    category_id: Optional[int] = Query(default=None, gt=0),
    skin_type: Optional[str] = Query(default=None),
    min_price: Optional[float] = Query(default=None, ge=0),
    max_price: Optional[float] = Query(default=None, ge=0),
    in_stock_only: bool = Query(default=False),
    include_stock: bool = Query(default=True),
):
    conditions: List[str] = ["p.is_active = ?"]
    params: List[Any] = [True if os.getenv("DATABASE_URL", "").startswith("postgres") else 1]

    if search:
        conditions.append("(LOWER(p.name) LIKE LOWER(?) OR LOWER(p.brand) LIKE LOWER(?) OR LOWER(p.description) LIKE LOWER(?))")
        term = f"%{search.strip()}%"
        params.extend([term, term, term])
    if category_id is not None:
        conditions.append("p.category_id = ?")
        params.append(category_id)
    elif category and category.lower() != "all":
        conditions.append("LOWER(c.name) = LOWER(?)")
        params.append(category.strip())
    if skin_type and skin_type.lower() != "all":
        conditions.append("LOWER(p.skin_type) = LOWER(?)")
        params.append(skin_type.strip())
    if min_price is not None:
        conditions.append("COALESCE(p.discount_price, p.price) >= ?")
        params.append(min_price)
    if max_price is not None:
        conditions.append("COALESCE(p.discount_price, p.price) <= ?")
        params.append(max_price)

    where_sql = " AND ".join(conditions)
    sql = f"""
        SELECT p.*, c.name AS category_name
        FROM products p
        JOIN categories c ON c.id = p.category_id
        WHERE {where_sql}
        ORDER BY p.id ASC
    """
    with db_session() as db:
        rows = db.query_all(sql, tuple(params))

    stock_map = _fetch_stock_map() if include_stock else {}
    products = [_enrich_product(r, stock_map.get(int(r["id"]))) for r in rows]
    if in_stock_only and include_stock:
        products = [p for p in products if p["available_quantity"] > 0]

    return {"total_products": len(products), "products": products}


@app.get("/products/{product_id}")
def get_product(product_id: int):
    with db_session() as db:
        row = db.query_one(
            """
            SELECT p.*, c.name AS category_name
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (product_id,),
        )
    if not row:
        raise HTTPException(status_code=404, detail="Product not found")
    stock_info = _fetch_single_stock(product_id)
    return _enrich_product(row, stock_info)


@app.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductCreate, _admin: Dict[str, Any] = Depends(require_admin)):
    if payload.discount_price is not None and payload.discount_price >= payload.price:
        raise HTTPException(status_code=422, detail="Discount price must be lower than regular price.")

    with db_transaction() as db:
        cat = db.query_one("SELECT id, name FROM categories WHERE id = ?", (payload.category_id,))
        if not cat:
            raise HTTPException(status_code=404, detail="Category not found")
        prod_id = db.execute_insert(
            """
            INSERT INTO products
            (name, brand, description, category_id, price, discount_price, ingredients, skin_type, size_volume, image_url, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.name.strip(),
                payload.brand.strip(),
                payload.description.strip(),
                payload.category_id,
                payload.price,
                payload.discount_price,
                payload.ingredients.strip(),
                payload.skin_type.strip(),
                payload.size_volume.strip(),
                payload.image_url.strip(),
                True if db.postgres else 1,
            ),
        )
        row = db.query_one(
            """
            SELECT p.*, c.name AS category_name
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (prod_id,),
        )

    # Initialize stock via Inventory Service REST call
    stock_info = {"quantity_available": payload.initial_stock, "low_stock_threshold": payload.low_stock_threshold}
    try:
        with _get_inventory_client() as client:
            client.post(
                "/inventory/init",
                json={
                    "product_id": prod_id,
                    "quantity_available": payload.initial_stock,
                    "low_stock_threshold": payload.low_stock_threshold,
                },
                headers={"X-Internal-Key": INTERNAL_SERVICE_KEY},
            )
    except Exception:
        pass

    return {"message": "Product created successfully", "product": _enrich_product(row, stock_info)}


@app.put("/products/{product_id}")
def update_product(product_id: int, payload: ProductUpdate, _admin: Dict[str, Any] = Depends(require_admin)):
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status_code=400, detail="No fields supplied for update.")

    with db_transaction() as db:
        existing = db.query_one("SELECT * FROM products WHERE id = ?", (product_id,))
        if not existing:
            raise HTTPException(status_code=404, detail="Product not found")
        if "category_id" in updates:
            cat = db.query_one("SELECT id FROM categories WHERE id = ?", (updates["category_id"],))
            if not cat:
                raise HTTPException(status_code=404, detail="Category not found")

        new_price = updates.get("price", existing["price"])
        new_discount = updates.get("discount_price", existing["discount_price"])
        if new_discount is not None:
            if new_discount <= 0 or new_discount >= new_price:
                raise HTTPException(status_code=422, detail="Discount price must be > 0 and less than regular price.")

        set_clauses = []
        values: List[Any] = []
        for col, val in updates.items():
            if col == "is_active" and not db.postgres:
                val = 1 if val else 0
            set_clauses.append(f"{col} = ?")
            values.append(val)
        values.append(product_id)

        db.execute(f"UPDATE products SET {', '.join(set_clauses)} WHERE id = ?", tuple(values))
        row = db.query_one(
            """
            SELECT p.*, c.name AS category_name
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE p.id = ?
            """,
            (product_id,),
        )

    stock_info = _fetch_single_stock(product_id)
    return {"message": "Product updated successfully", "product": _enrich_product(row, stock_info)}


@app.delete("/products/{product_id}")
def delete_product(product_id: int, _admin: Dict[str, Any] = Depends(require_admin)):
    with db_transaction() as db:
        deleted = db.execute("DELETE FROM products WHERE id = ?", (product_id,))
        if deleted == 0:
            raise HTTPException(status_code=404, detail="Product not found")
    return {"message": "Product deleted successfully"}
