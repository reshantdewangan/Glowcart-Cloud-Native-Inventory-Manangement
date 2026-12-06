# GlowCart – Cloud-Native Cosmetics E-Commerce Platform

**Digital Transformation Project:** *Cloud-Native Inventory Management using Microservices + DevOps/MLOps*

GlowCart combines a modern cosmetics shopping storefront with three independent FastAPI microservices, PostgreSQL, Docker Compose, GitHub Actions CI/CD, Kubernetes (Minikube) with HPA autoscaling, Locust load testing, and Prometheus observability.

---

## Architecture Overview

- **Product Service (`:8001`)** — Cosmetics catalog, categories (`Skincare`, `Haircare`, `Body Care`, `Fragrances`), search, filtering (`category`, `skin_type`, `price`), and product details.
- **Inventory Service (`:8002`)** — Real-time stock quantities, `stock-in` / `stock-out`, atomic checkout deduction (prevents negative inventory), low-stock alerts, and audit transaction logs.
- **Order Service (`:8003`)** — JWT authentication & RBAC (`customer` / `admin`), shopping cart with stock validation, COD & simulated card checkout, customer order history, and admin order fulfillment.
- **Frontend (`:3000` / `:80`)** — 11-page responsive Bootstrap 5 storefront & Admin Dashboard proxying `/api/products/*`, `/api/inventory/*`, and `/api/orders/*`.

See [PRD.md](PRD.md) for the complete 24-section Product Requirements Document.

---

## Demo Accounts (Seeded Automatically)

| Role | Email | Password |
|------|-------|----------|
| **Admin** | `admin@glowcart.com` | `Admin@123` |
| **Customer** | `ananya@glowcart.com` | `Glow@123` |

---

## Stage 1: Run Locally (Zero Extra Setup)

```powershell
cd GlowCart
python run_local.py
```

Open **http://localhost:3000** in your browser.
- Product Service Docs: `http://127.0.0.1:8001/docs`
- Inventory Service Docs: `http://127.0.0.1:8002/docs`
- Order Service Docs: `http://127.0.0.1:8003/docs`

### Run Automated Tests

```powershell
$env:PYTHONPATH="."
python -m unittest discover -s tests -v
```

---

## Stage 2: Run with Docker Compose (PostgreSQL + Prometheus)

```bash
docker compose up --build
```

- Storefront: `http://localhost:3000`
- Prometheus UI: `http://localhost:9090`

---

## Stage 3: CI/CD (GitHub Actions)

Configured in `.github/workflows/ci.yml`:
1. Runs `pytest -v tests/` on every push/PR.
2. Builds all 4 Docker images (`product-service`, `inventory-service`, `order-service`, `frontend`).

---

## Stage 4 & 5: Kubernetes (Minikube), HPA & Locust Stress Testing

```bash
# 1. Start Minikube and enable metrics-server for HPA
minikube start
minikube addons enable metrics-server

# 2. Build images inside Minikube's Docker daemon
eval $(minikube docker-env)
docker build -f services/product_service/Dockerfile -t glowcart/product-service:latest .
docker build -f services/inventory_service/Dockerfile -t glowcart/inventory-service:latest .
docker build -f services/order_service/Dockerfile -t glowcart/order-service:latest .
docker build -f frontend/Dockerfile -t glowcart/frontend:latest .

# 3. Apply Kubernetes manifests
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/postgres.yaml
kubectl apply -f k8s/product-service.yaml
kubectl apply -f k8s/inventory-service.yaml
kubectl apply -f k8s/order-service.yaml
kubectl apply -f k8s/frontend.yaml
kubectl apply -f k8s/hpa.yaml
kubectl apply -f k8s/prometheus.yaml

# 4. Access frontend & Prometheus
minikube service frontend -n glowcart --url
minikube service prometheus -n glowcart --url

# 5. Simulate traffic with Locust and watch HPA scale pods
locust -f load_testing/locustfile.py --host=<FRONTEND_URL>
kubectl get hpa -n glowcart -w
```
