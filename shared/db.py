"""
Unified database layer supporting PostgreSQL (Docker/Kubernetes) and SQLite (local/CI).
Provides parameterized query helpers, automatic schema initialization, and transactions.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence

try:
    import psycopg2
    from psycopg2.extras import RealDictCursor
except ImportError:  # pragma: no cover - optional for local SQLite mode
    psycopg2 = None
    RealDictCursor = None

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "glowcart.db"


def get_database_url() -> str:
    return os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")


def is_postgres() -> bool:
    url = get_database_url().lower()
    return url.startswith("postgresql://") or url.startswith("postgres://")


def _sqlite_path_from_url(url: str) -> str:
    if url.startswith("sqlite:///"):
        return url[len("sqlite:///") :]
    if url.startswith("sqlite://"):
        return url[len("sqlite://") :]
    return str(DEFAULT_DB_PATH)


def _normalize_row(row: Any) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    data = dict(row)
    for key, val in data.items():
        if isinstance(val, Decimal):
            data[key] = float(val)
    return data


def _adapt_sql(sql: str, postgres: bool) -> str:
    if postgres:
        return sql.replace("?", "%s")
    return sql


class DBConnection:
    """Thin wrapper normalizing SQLite and PostgreSQL cursor operations."""

    def __init__(self, conn: Any, postgres: bool) -> None:
        self.conn = conn
        self.postgres = postgres

    def query_all(self, sql: str, params: Sequence[Any] = ()) -> List[Dict[str, Any]]:
        adapted = _adapt_sql(sql, self.postgres)
        if self.postgres:
            with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(adapted, params)
                return [_normalize_row(r) for r in cur.fetchall()]  # type: ignore[misc]
        cur = self.conn.execute(adapted, params)
        return [_normalize_row(r) for r in cur.fetchall()]  # type: ignore[misc]

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> Optional[Dict[str, Any]]:
        adapted = _adapt_sql(sql, self.postgres)
        if self.postgres:
            with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(adapted, params)
                return _normalize_row(cur.fetchone())
        cur = self.conn.execute(adapted, params)
        return _normalize_row(cur.fetchone())

    def execute(self, sql: str, params: Sequence[Any] = ()) -> int:
        adapted = _adapt_sql(sql, self.postgres)
        if self.postgres:
            with self.conn.cursor() as cur:
                cur.execute(adapted, params)
                return cur.rowcount
        cur = self.conn.execute(adapted, params)
        return cur.rowcount

    def execute_insert(self, sql: str, params: Sequence[Any] = ()) -> int:
        adapted = _adapt_sql(sql, self.postgres)
        if self.postgres:
            if "returning" not in adapted.lower():
                adapted = f"{adapted} RETURNING id"
            with self.conn.cursor() as cur:
                cur.execute(adapted, params)
                row = cur.fetchone()
                return int(row[0])
        cur = self.conn.execute(adapted, params)
        return int(cur.lastrowid)


def _open_raw_connection() -> tuple[Any, bool]:
    url = get_database_url()
    if is_postgres():
        if psycopg2 is None:
            raise RuntimeError("psycopg2-binary is required for PostgreSQL connections.")
        conn = psycopg2.connect(url)
        return conn, True

    db_path = _sqlite_path_from_url(url)
    if db_path != ":memory:":
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA busy_timeout=10000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn, False


@contextmanager
def db_transaction() -> Iterator[DBConnection]:
    """Yield a transactional DBConnection, committing on exit or rolling back on error."""
    conn, pg = _open_raw_connection()
    wrapper = DBConnection(conn, pg)
    try:
        if not pg:
            conn.execute("BEGIN IMMEDIATE")
        yield wrapper
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def db_session() -> Iterator[DBConnection]:
    """Yield a read/write DBConnection for standard requests."""
    conn, pg = _open_raw_connection()
    wrapper = DBConnection(conn, pg)
    try:
        if not pg:
            conn.execute("BEGIN")
        yield wrapper
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


_SQLITE_SCHEMA_STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS categories (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL UNIQUE,
        description TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        brand TEXT NOT NULL,
        description TEXT NOT NULL,
        category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE RESTRICT,
        price REAL NOT NULL CHECK (price > 0),
        discount_price REAL CHECK (discount_price IS NULL OR discount_price > 0),
        ingredients TEXT NOT NULL,
        skin_type TEXT DEFAULT 'All Skin Types',
        size_volume TEXT NOT NULL,
        image_url TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS inventory (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL UNIQUE,
        quantity_available INTEGER NOT NULL DEFAULT 0 CHECK (quantity_available >= 0),
        low_stock_threshold INTEGER NOT NULL DEFAULT 10 CHECK (low_stock_threshold >= 0),
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS inventory_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        product_id INTEGER NOT NULL,
        change_type TEXT NOT NULL CHECK (change_type IN ('INITIAL', 'STOCK_IN', 'STOCK_OUT', 'ORDER_DEDUCTION', 'ORDER_RESTORE')),
        quantity_change INTEGER NOT NULL,
        balance_after INTEGER NOT NULL CHECK (balance_after >= 0),
        reference_note TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'customer' CHECK (role IN ('customer', 'admin')),
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS carts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS cart_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        cart_id INTEGER NOT NULL REFERENCES carts(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        UNIQUE (cart_id, product_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_number TEXT NOT NULL UNIQUE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
        status TEXT NOT NULL DEFAULT 'Confirmed' CHECK (status IN ('Pending', 'Confirmed', 'Packed', 'Shipped', 'Delivered', 'Cancelled')),
        payment_method TEXT NOT NULL CHECK (payment_method IN ('COD', 'SIMULATED_CARD')),
        payment_status TEXT NOT NULL DEFAULT 'Pending on Delivery',
        total_amount REAL NOT NULL CHECK (total_amount >= 0),
        shipping_address TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
        product_id INTEGER NOT NULL,
        product_name TEXT NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        unit_price REAL NOT NULL CHECK (unit_price >= 0),
        line_total REAL NOT NULL CHECK (line_total >= 0)
    )
    """,
]


def ensure_schema() -> None:
    """Create tables if they do not already exist."""
    if is_postgres():
        init_sql_path = Path(__file__).resolve().parent.parent / "database" / "init.sql"
        if init_sql_path.exists():
            sql_text = init_sql_path.read_text(encoding="utf-8")
            with db_transaction() as db:
                with db.conn.cursor() as cur:
                    cur.execute(sql_text)
        return

    with db_transaction() as db:
        for stmt in _SQLITE_SCHEMA_STATEMENTS:
            db.conn.execute(stmt)
