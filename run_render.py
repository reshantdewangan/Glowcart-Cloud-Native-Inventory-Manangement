"""
Render entrypoint for GlowCart's single-service free-tier deployment.

The three existing FastAPI applications remain separate modules/sub-apps, but
are mounted in one Uvicorn process to reduce memory usage on Render Free.
Their service-to-service HTTP calls loop back through the mounted API paths.
"""

from __future__ import annotations

import os
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def build_app() -> FastAPI:
    database_url = os.getenv("DATABASE_URL", "").strip()
    jwt_secret = os.getenv("JWT_SECRET", "").strip()
    internal_key = os.getenv("INTERNAL_SERVICE_KEY", "").strip()

    missing = [
        key for key, value in (
            ("DATABASE_URL", database_url),
            ("JWT_SECRET", jwt_secret),
            ("INTERNAL_SERVICE_KEY", internal_key),
        ) if not value
    ]
    if missing:
        raise RuntimeError(
            "Set these Render environment variables before deployment: "
            + ", ".join(missing)
        )

    # Set these BEFORE importing the service modules because each service
    # reads its peer URL into a module-level constant during import.
    port = int(os.getenv("PORT", "10000"))
    loopback = f"http://127.0.0.1:{port}"
    os.environ["PRODUCT_SERVICE_URL"] = f"{loopback}/api/products"
    os.environ["INVENTORY_SERVICE_URL"] = f"{loopback}/api/inventory"

    from services.product_service.main import app as product_app
    from services.inventory_service.main import app as inventory_app
    from services.order_service.main import app as order_app

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Run each existing FastAPI lifespan in sequence. Each lifespan
        # initializes the same schema and idempotent seed data.
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(
                product_app.router.lifespan_context(product_app)
            )
            await stack.enter_async_context(
                inventory_app.router.lifespan_context(inventory_app)
            )
            await stack.enter_async_context(
                order_app.router.lifespan_context(order_app)
            )
            yield

    gateway = FastAPI(
        title="GlowCart",
        description="GlowCart storefront and mounted Product, Inventory, and Order APIs",
        lifespan=lifespan,
    )

    @gateway.get("/health", include_in_schema=False)
    def health():
        return {"status": "healthy", "service": "glowcart"}

    # Prefixes match frontend/assets/js/api.js.
    gateway.mount("/api/products", product_app)
    gateway.mount("/api/inventory", inventory_app)
    gateway.mount("/api/orders", order_app)

    # Serve the existing multi-page HTML/CSS/JS storefront.
    gateway.mount(
        "/",
        StaticFiles(directory=str(FRONTEND_DIR), html=True),
        name="frontend",
    )
    return gateway


if __name__ == "__main__":
    app = build_app()
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.getenv("PORT", "10000")),
        log_level="info",
    )
