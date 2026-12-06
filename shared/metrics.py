"""
Prometheus instrumentation middleware and /metrics endpoint for GlowCart services.
"""

from __future__ import annotations

import time
from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest


def setup_metrics(app: FastAPI, service_name: str) -> None:
    """Attach HTTP Prometheus metrics middleware and /metrics endpoint to a FastAPI app."""
    registry = CollectorRegistry()
    request_counter = Counter(
        "glowcart_http_requests_total",
        "Total HTTP requests processed by service",
        ["service", "method", "endpoint", "status_code"],
        registry=registry,
    )
    request_latency = Histogram(
        "glowcart_http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["service", "method", "endpoint"],
        buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
        registry=registry,
    )

    @app.middleware("http")
    async def prometheus_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)
        start = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start
        route = request.scope.get("route")
        endpoint = route.path if route else request.url.path
        request_counter.labels(
            service=service_name,
            method=request.method,
            endpoint=endpoint,
            status_code=str(response.status_code),
        ).inc()
        request_latency.labels(
            service=service_name,
            method=request.method,
            endpoint=endpoint,
        ).observe(duration)
        return response

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)
