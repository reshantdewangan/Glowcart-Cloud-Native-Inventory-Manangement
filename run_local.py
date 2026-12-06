"""
GlowCart Local Development Runner
Starts all 3 FastAPI microservices (ports 8001, 8002, 8003) and a local
API-Gateway + Static Frontend server on http://localhost:3000.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import httpx
import uvicorn
from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = ROOT_DIR / "frontend"

SERVICE_TARGETS = {
    "products": "http://127.0.0.1:8001",
    "inventory": "http://127.0.0.1:8002",
    "orders": "http://127.0.0.1:8003",
}


def create_gateway_app() -> FastAPI:
    gateway = FastAPI(title="GlowCart Local Gateway", docs_url=None, redoc_url=None)

    @gateway.api_route(
        "/api/{service}/{path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    )
    async def proxy_api(service: str, path: str, request: Request):
        target_base = SERVICE_TARGETS.get(service)
        if not target_base:
            return Response(status_code=404, content='{"detail":"Unknown service"}', media_type="application/json")

        url = f"{target_base}/{path}"
        if request.url.query:
            url = f"{url}?{request.url.query}"

        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower() not in {"host", "content-length"}
        }
        body = await request.body()

        async with httpx.AsyncClient(timeout=15.0) as client:
            upstream = await client.request(
                method=request.method,
                url=url,
                headers=headers,
                content=body,
            )

        excluded = {"content-encoding", "transfer-encoding", "connection"}
        resp_headers = {k: v for k, v in upstream.headers.items() if k.lower() not in excluded}
        return Response(content=upstream.content, status_code=upstream.status_code, headers=resp_headers)

    @gateway.get("/")
    def serve_root():
        return FileResponse(FRONTEND_DIR / "index.html")

    gateway.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
    return gateway


def main() -> None:
    env = os.environ.copy()
    env.setdefault("PYTHONPATH", str(ROOT_DIR))
    env.setdefault("DATABASE_URL", f"sqlite:///{ROOT_DIR / 'glowcart.db'}")
    env.setdefault("PRODUCT_SERVICE_URL", "http://127.0.0.1:8001")
    env.setdefault("INVENTORY_SERVICE_URL", "http://127.0.0.1:8002")

    specs = [
        ("Product Service", "services.product_service.main:app", "8001"),
        ("Inventory Service", "services.inventory_service.main:app", "8002"),
        ("Order Service", "services.order_service.main:app", "8003"),
    ]

    procs = []
    try:
        for name, target, port in specs:
            print(f"[GlowCart] Starting {name} on http://127.0.0.1:{port} ...")
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", target, "--host", "127.0.0.1", "--port", port],
                cwd=str(ROOT_DIR),
                env=env,
            )
            procs.append(proc)

        time.sleep(1.5)
        print("[GlowCart] Starting Frontend & API Gateway on http://127.0.0.1:3000 ...")
        uvicorn.run(create_gateway_app(), host="127.0.0.1", port=3000, log_level="info")
    except KeyboardInterrupt:
        print("\n[GlowCart] Shutting down services...")
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.send_signal(signal.SIGTERM)
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    main()
