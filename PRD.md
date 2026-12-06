# Product Requirements Document (PRD)
# GlowCart – Cloud-Native Cosmetics E-Commerce Platform

**Project Title:** Cloud-Native Inventory Management using Microservices + DevOps/MLOps  
**Practical Implementation:** GlowCart – Cloud-Native Cosmetics E-Commerce Platform  
**Document Version:** 1.0  
**Target Audience:** Academic Evaluation Committee, Software Engineering & DevOps Reviewers, Individual Student Developer  

---

## 1. Executive Summary

**GlowCart** is a cloud-native cosmetics and personal-care e-commerce platform designed as the practical implementation of the final-year Digital Transformation project, *"Cloud-Native Inventory Management using Microservices + DevOps/MLOps"*.

Traditional monolithic e-commerce applications struggle with tight coupling between storefront catalog browsing, real-time stock tracking, and order processing—often leading to overselling, deployment bottlenecks, and poor scalability during traffic spikes. GlowCart addresses these challenges using a beginner-friendly yet production-inspired **three-microservice architecture** built with **Python (FastAPI)**, backed by **PostgreSQL**, paired with a clean **HTML5/CSS3/Bootstrap 5/JavaScript** storefront and admin dashboard.

From a DevOps perspective, GlowCart demonstrates the complete cloud-native lifecycle without requiring paid cloud infrastructure:
- **Containerization:** Independent Docker images orchestrated via Docker Compose.
- **CI/CD Automation:** Automated testing and container build validation via GitHub Actions.
- **Orchestration & Autoscaling:** Deployment on local Kubernetes (Minikube) with Horizontal Pod Autoscaler (HPA) reacting to simulated traffic from Locust.
- **Observability:** Real-time HTTP latency, request throughput, and service metrics scraped by Prometheus.

---

## 2. Project Overview

GlowCart enables customers to discover, search, filter, and purchase beauty and personal-care items across four core cosmetics categories:
1. **Skincare** (cleansers, serums, moisturizers, sunscreens)
2. **Haircare** (shampoos, conditioners, hair oils, serums)
3. **Body Care** (body lotions, scrubs, shower gels)
4. **Fragrances** (eau de parfum, body mists)

Administrators manage the product catalog, monitor inventory levels, execute stock-in/stock-out operations, receive low-stock alerts, and update customer order statuses through a dedicated Admin Dashboard.

The backend separates responsibilities into three independent RESTful services—**Product Service**, **Inventory Service**, and **Order Service**—ensuring accurate stock synchronization during checkout and demonstrating horizontal scalability under load.

---

## 3. Problem Statement

Small and growing online beauty retailers frequently face three operational and technical problems:
1. **Overselling and Inventory Drift:** When inventory checks are not isolated or atomically enforced during checkout, concurrent purchases can drive stock below zero or confirm orders for out-of-stock items.
2. **Monolithic Scaling Bottlenecks:** In a tightly coupled monolith, high browsing traffic on product listings forces scaling of the entire application rather than only the read-heavy Product Service.
3. **Manual Deployment & Zero Observability:** Lack of automated CI/CD testing, containerization, and metrics monitoring makes updates error-prone and hides performance degradation during promotional sales spikes.

**Solution:** GlowCart decouples catalog management, stock control, and order fulfillment into independent containerized microservices with atomic stock deduction, automated CI/CD checks, Kubernetes HPA autoscaling, and Prometheus monitoring.

---

## 4. Business Objectives

| # | Objective | Measurable Success Indicator |
|---|-----------|------------------------------|
| 1 | Functional Cosmetics Storefront | Customers can browse, filter, manage cart, and place COD or simulated card orders across 11 UI pages. |
| 2 | Microservices Separation | 3 independent FastAPI services (`product-service`, `inventory-service`, `order-service`) communicate over REST APIs. |
| 3 | Zero Negative Inventory | Atomic stock deduction prevents overselling; stock quantity never drops below `0`. |
| 4 | Role-Based Access Control | Customers and Admins authenticate via JWT; admin endpoints reject customer tokens (`403 Forbidden`). |
| 5 | Full Containerization | All services + frontend + PostgreSQL run together via `docker compose up`. |
| 6 | Automated CI/CD Pipeline | GitHub Actions runs automated `pytest` suites and builds Docker images on every push/PR. |
| 7 | Kubernetes & Autoscaling | Services deploy to Minikube; HPA scales pod replicas when Locust generates CPU load. |
| 8 | Prometheus Observability | Each service exposes `/metrics` scraped at 15s intervals by Prometheus. |

---

## 5. Target Users and Personas

### Persona A: Customer — *Ananya (22, University Student & Skincare Enthusiast)*
- **Goals:** Quickly find hydrating skincare products suitable for dry/combination skin, verify stock availability, compare prices, add items to cart, and place a Cash-on-Delivery (COD) or simulated card order.
- **Pain Points:** Frustrated when items go out of stock after checkout or when websites are cluttered and slow on mobile.
- **Permissions (`role: customer`):** Register, log in/out, browse/search/filter products, view product details, manage own cart, place orders, view own order history.

### Persona B: Store Administrator — *Rohan (28, Operations & Inventory Manager)*
- **Goals:** Add new seasonal cosmetics SKUs, replenish stock (`stock-in`), record damaged/expired stock (`stock-out`), spot low-stock items early, track total sales value, and update order fulfillment status.
- **Pain Points:** Manual spreadsheets cause missed restocks and delayed customer shipments.
- **Permissions (`role: admin`):** Full access to Admin Dashboard, Product & Category CRUD, Inventory Stock-In/Stock-Out, Low-Stock Alerts, Transaction Logs, and All-Orders Management.

---

## 6. Functional Requirements

### 6.1 Customer Authentication & RBAC
- **FR-AUTH-01:** Customers can register with full name, email, and password (stored using salted PBKDF2-SHA256 password hashing).
- **FR-AUTH-02:** Customers and Admins can log in with email and password to receive a signed JWT bearer token containing `user_id`, `email`, and `role`.
- **FR-AUTH-03:** Protected customer endpoints require a valid JWT (`401 Unauthorized` if missing/invalid).
- **FR-AUTH-04:** Admin endpoints enforce `role == "admin"` (`403 Forbidden` for customer accounts).

### 6.2 Product Catalogue & Search
- **FR-PROD-01:** Display cosmetics products with image, name, brand, category, price, optional discount price, and live availability badge (`In Stock`, `Low Stock`, `Out of Stock`).
- **FR-PROD-02:** Support search by product name or brand keyword.
- **FR-PROD-03:** Support filtering by category (`Skincare`, `Haircare`, `Body Care`, `Fragrances`), price range (`min_price`, `max_price`), and `skin_type` (`All Skin Types`, `Oily`, `Dry`, `Sensitive`, `Combination`).

### 6.3 Product Details
- **FR-PROD-04:** Each product record stores and displays:
  - Name, description, image URL, brand name, category
  - Price and optional discount price
  - Key ingredients list
  - Suitable skin type (optional)
  - Size or volume (e.g., `30 ml`, `200 ml`, `50 g`)
  - Live available quantity fetched from Inventory Service

### 6.4 Shopping Cart
- **FR-CART-01:** Authenticated customers can add products, update quantities, remove items, or clear their cart.
- **FR-CART-02:** Cart calculates item subtotals (using `discount_price` if present, else `price`) and cart total.
- **FR-CART-03:** Adding or updating cart quantity validates against Inventory Service and blocks requests exceeding available stock (`400 Bad Request`).

### 6.5 Checkout and Order Management
- **FR-ORD-01:** Customer enters shipping address (recipient name, street, city, state, postal code, phone) and selects payment method (`COD` or `SIMULATED_CARD`).
- **FR-ORD-02:** Checkout validates cart items, verifies prices, atomically deducts inventory via Inventory Service, generates a unique order number (e.g., `GC-20261203-A1B2C3`), and clears the cart.
- **FR-ORD-03:** Customers can view their order history and individual order details.
- **FR-ORD-04:** Admins can view all customer orders and update order status (`Pending` → `Confirmed` → `Packed` → `Shipped` → `Delivered` or `Cancelled`).

### 6.6 Inventory Management
- **FR-INV-01:** Track `quantity_available` and `low_stock_threshold` per `product_id`.
- **FR-INV-02:** Support admin `stock-in` (restock) and `stock-out` (manual adjustment/damage) operations.
- **FR-INV-03:** Automatically deduct stock on checkout and reject any operation that would yield `quantity_available < 0`.
- **FR-INV-04:** Flag products where `quantity_available <= low_stock_threshold` as low-stock alerts.
- **FR-INV-05:** Log every stock change in `inventory_transactions` with change type (`STOCK_IN`, `STOCK_OUT`, `ORDER_DEDUCTION`, `ORDER_RESTORE`), delta, resulting balance, reference, and timestamp.

### 6.7 Admin Dashboard
- **FR-ADM-01:** Display summary KPIs: Total Products, Total Orders, Total Available Stock, Low-Stock Product Count, and Total Sales Value.
- **FR-ADM-02:** Render visual charts (category stock distribution and order status breakdown) and a Recent Orders table.

---

## 7. Non-Functional Requirements

| Category | Requirement |
|----------|-------------|
| **Performance** | Product catalog and single-item reads respond within `< 200 ms` under normal local load. |
| **Scalability** | Stateless FastAPI microservices scale horizontally via Kubernetes HPA (1 to 5 replicas at 60% CPU threshold). |
| **Data Integrity** | Atomic stock deduction prevents negative inventory even under concurrent checkout requests. |
| **Security** | Salted password hashing (PBKDF2-HMAC-SHA256), stateless HS256 JWT tokens, RBAC enforcement, non-hardcoded secrets via K8s Secrets / environment variables. |
| **Portability** | Runs identically with PostgreSQL (Docker/K8s) or SQLite (zero-setup local dev & CI) via SQLAlchemy ORM. |
| **Observability** | All 3 services expose Prometheus-formatted `/metrics` and `/health` endpoints. |
| **Maintainability** | Clear modular directory layout, Pydantic schema validation, and automated `pytest` coverage. |

---

## 8. Technology Stack

| Layer / Component | Technology | Rationale |
|-------------------|------------|-----------|
| **Frontend UI** | HTML5, CSS3, Bootstrap 5, Vanilla JavaScript | Beginner-friendly, zero build-step complexity, responsive luxury beauty storefront. |
| **Backend Services** | Python 3.11+, FastAPI, Uvicorn | High performance, automatic OpenAPI docs (`/docs`), Pydantic validation. |
| **ORM & Database** | SQLAlchemy 2.0, PostgreSQL 16 (SQLite fallback for local/CI tests) | Industry-standard relational DB with clean service-level table ownership. |
| **API Communication** | REST (JSON over HTTP), `httpx` | Simple, debuggable synchronous inter-service communication. |
| **Authentication** | PyJWT (HS256) + PBKDF2-SHA256 | Stateless token verification across all three microservices. |
| **Containerization** | Docker, Docker Compose, Nginx | Reproducible builds and reverse-proxy routing for frontend + APIs. |
| **CI/CD** | GitHub Actions | Free automated test execution and Docker image build verification. |
| **Orchestration & Scaling** | Kubernetes, Minikube, Kubernetes HPA | Production-grade container orchestration locally without cloud costs. |
| **Monitoring & Load Testing** | Prometheus (`prometheus-client`), Locust | Real-time metrics collection and realistic traffic simulation. |

---

## 9. System Architecture

### 9.1 High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Users["End Users"]
        C["Customer Browser"]
        A["Admin Browser"]
    end

    subgraph K8s["Kubernetes Cluster (Minikube) / Docker Compose"]
        FE["Frontend & API Gateway<br/>(Nginx + Bootstrap UI :3000 / :80)"]

        subgraph Services["FastAPI Microservices"]
            PS["Product Service :8001<br/>Catalog & Categories"]
            IS["Inventory Service :8002<br/>Stock & Low-Stock Alerts"]
            OS["Order Service :8003<br/>Auth, Cart & Checkout"]
        end

        DB[("PostgreSQL 16<br/>Logical Ownership per Service")]
        PROM["Prometheus :9090<br/>Metrics Scraper"]
        HPA["Kubernetes HPA<br/>CPU-based Autoscaling"]
    end

    LOCUST["Locust Load Generator"]

    C --> FE
    A --> FE
    LOCUST -->|"Simulated Traffic"| FE

    FE -->|"/api/products/*"| PS
    FE -->|"/api/inventory/*"| IS
    FE -->|"/api/orders/* & /api/auth/*"| OS

    PS -->|"REST: Check Stock"| IS
    OS -->|"REST: Verify Prices"| PS
    OS -->|"REST: Deduct / Restore Stock"| IS

    PS --> DB
    IS --> DB
    OS --> DB

    PROM -.->|"Scrape /metrics"| PS
    PROM -.->|"Scrape /metrics"| IS
    PROM -.->|"Scrape /metrics"| OS
    HPA -.->|"Scale Pods"| Services
```

### 9.2 Customer Purchase Flow Across Architecture

1. **Browse & Search:** Customer opens the storefront; Nginx routes `/api/products/products` to **Product Service**, which queries `products` and `categories` and fetches live stock counts from **Inventory Service**.
2. **Add to Cart:** Customer clicks *Add to Cart*. **Order Service** checks the product exists (via Product Service) and confirms requested quantity ≤ available stock (via Inventory Service) before writing to `cart_items`.
3. **Checkout & Atomic Stock Deduction:** Customer submits shipping address and payment method (`COD` or `SIMULATED_CARD`) to **Order Service** (`POST /orders/checkout`).
4. **Inter-Service Orchestration:**
   - Order Service fetches authoritative product details & pricing from **Product Service**.
   - Order Service calls **Inventory Service** (`POST /inventory/deduct`) to atomically validate and decrement stock and log an `ORDER_DEDUCTION` transaction.
   - If Inventory Service returns `409 Conflict` (insufficient stock), checkout aborts cleanly without creating an order.
   - Order Service persists `orders` and `order_items`, clears `cart_items`, and returns the unique order confirmation ID.

---

## 10. Microservices Design

GlowCart strictly implements **three independent backend services**:

| Microservice | Port | Owned Tables | Core Responsibilities |
|--------------|------|--------------|-----------------------|
| **Product Service** | `8001` | `categories`, `products` | Product CRUD, category management, search/filtering, product detail retrieval. |
| **Inventory Service** | `8002` | `inventory`, `inventory_transactions` | Stock tracking, stock-in/out, availability checks, atomic deduction, low-stock alerts, audit log. |
| **Order Service** | `8003` | `users`, `carts`, `cart_items`, `orders`, `order_items` | User auth/RBAC, shopping cart management, checkout orchestration, order history, admin order status updates. |

### Inter-Service Decoupling Strategy
- **Logical Database Separation:** Although a single PostgreSQL instance is used to keep local/Minikube setup lightweight, each service strictly reads and writes **only its own tables**.
- **Loose Coupling via `product_id`:** `inventory`, `cart_items`, and `order_items` reference `product_id` as an integer identifier rather than cross-service foreign key joins. Services exchange state exclusively via REST APIs.
- **Stateless Auth:** Order Service issues HS256 JWT tokens; all three services validate tokens locally using a shared `JWT_SECRET` environment variable without extra network hops.

---

## 11. Database Design

### 11.1 Entity-Relationship Overview

```mermaid
erDiagram
    CATEGORIES ||--o{ PRODUCTS : contains
    PRODUCTS ||--|| INVENTORY : tracks
    PRODUCTS ||--o{ INVENTORY_TRANSACTIONS : logs
    USERS ||--o| CARTS : owns
    CARTS ||--o{ CART_ITEMS : contains
    USERS ||--o{ ORDERS : places
    ORDERS ||--o{ ORDER_ITEMS : includes

    CATEGORIES {
        int id PK
        varchar name UK
        text description
        timestamp created_at
    }
    PRODUCTS {
        int id PK
        varchar name
        varchar brand
        text description
        int category_id FK
        numeric price
        numeric discount_price
        text ingredients
        varchar skin_type
        varchar size_volume
        text image_url
        boolean is_active
        timestamp created_at
    }
    INVENTORY {
        int id PK
        int product_id UK
        int quantity_available
        int low_stock_threshold
        timestamp updated_at
    }
    INVENTORY_TRANSACTIONS {
        int id PK
        int product_id
        varchar change_type
        int quantity_change
        int balance_after
        varchar reference_note
        timestamp created_at
    }
    USERS {
        int id PK
        varchar full_name
        varchar email UK
        varchar password_hash
        varchar role
        timestamp created_at
    }
    CARTS {
        int id PK
        int user_id UK
        timestamp updated_at
    }
    CART_ITEMS {
        int id PK
        int cart_id FK
        int product_id
        int quantity
    }
    ORDERS {
        int id PK
        varchar order_number UK
        int user_id FK
        varchar status
        varchar payment_method
        varchar payment_status
        numeric total_amount
        text shipping_address
        timestamp created_at
    }
    ORDER_ITEMS {
        int id PK
        int order_id FK
        int product_id
        varchar product_name
        int quantity
        numeric unit_price
        numeric line_total
    }
```

### 11.2 Table Definitions & Service Ownership

1. **`categories`** *(Owned by Product Service)*
   - `id` (`SERIAL PRIMARY KEY`), `name` (`VARCHAR(100) UNIQUE NOT NULL`), `description` (`TEXT`), `created_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
2. **`products`** *(Owned by Product Service)*
   - `id` (`SERIAL PRIMARY KEY`), `name` (`VARCHAR(200) NOT NULL`), `brand` (`VARCHAR(120) NOT NULL`), `description` (`TEXT NOT NULL`), `category_id` (`INTEGER REFERENCES categories(id) ON DELETE RESTRICT`), `price` (`NUMERIC(10,2) NOT NULL CHECK (price > 0)`), `discount_price` (`NUMERIC(10,2) CHECK (discount_price IS NULL OR discount_price > 0)`), `ingredients` (`TEXT NOT NULL`), `skin_type` (`VARCHAR(80)`), `size_volume` (`VARCHAR(50) NOT NULL`), `image_url` (`TEXT NOT NULL`), `is_active` (`BOOLEAN DEFAULT TRUE`), `created_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
3. **`inventory`** *(Owned by Inventory Service)*
   - `id` (`SERIAL PRIMARY KEY`), `product_id` (`INTEGER UNIQUE NOT NULL`), `quantity_available` (`INTEGER NOT NULL CHECK (quantity_available >= 0)`), `low_stock_threshold` (`INTEGER NOT NULL DEFAULT 10 CHECK (low_stock_threshold >= 0)`), `updated_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
4. **`inventory_transactions`** *(Owned by Inventory Service)*
   - `id` (`SERIAL PRIMARY KEY`), `product_id` (`INTEGER NOT NULL`), `change_type` (`VARCHAR(30) NOT NULL`), `quantity_change` (`INTEGER NOT NULL`), `balance_after` (`INTEGER NOT NULL CHECK (balance_after >= 0)`), `reference_note` (`VARCHAR(255)`), `created_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
5. **`users`** *(Owned by Order Service)*
   - `id` (`SERIAL PRIMARY KEY`), `full_name` (`VARCHAR(120) NOT NULL`), `email` (`VARCHAR(180) UNIQUE NOT NULL`), `password_hash` (`VARCHAR(255) NOT NULL`), `role` (`VARCHAR(20) NOT NULL DEFAULT 'customer' CHECK (role IN ('customer','admin'))`), `created_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
6. **`carts`** *(Owned by Order Service)*
   - `id` (`SERIAL PRIMARY KEY`), `user_id` (`INTEGER UNIQUE NOT NULL REFERENCES users(id) ON DELETE CASCADE`), `updated_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
7. **`cart_items`** *(Owned by Order Service)*
   - `id` (`SERIAL PRIMARY KEY`), `cart_id` (`INTEGER NOT NULL REFERENCES carts(id) ON DELETE CASCADE`), `product_id` (`INTEGER NOT NULL`), `quantity` (`INTEGER NOT NULL CHECK (quantity > 0)`), `UNIQUE(cart_id, product_id)`
8. **`orders`** *(Owned by Order Service)*
   - `id` (`SERIAL PRIMARY KEY`), `order_number` (`VARCHAR(40) UNIQUE NOT NULL`), `user_id` (`INTEGER NOT NULL REFERENCES users(id)`), `status` (`VARCHAR(30) NOT NULL DEFAULT 'Pending'`), `payment_method` (`VARCHAR(30) NOT NULL`), `payment_status` (`VARCHAR(30) NOT NULL`), `total_amount` (`NUMERIC(10,2) NOT NULL CHECK (total_amount >= 0)`), `shipping_address` (`TEXT NOT NULL`), `created_at` (`TIMESTAMP DEFAULT CURRENT_TIMESTAMP`)
9. **`order_items`** *(Owned by Order Service)*
   - `id` (`SERIAL PRIMARY KEY`), `order_id` (`INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE`), `product_id` (`INTEGER NOT NULL`), `product_name` (`VARCHAR(200) NOT NULL`), `quantity` (`INTEGER NOT NULL CHECK (quantity > 0)`), `unit_price` (`NUMERIC(10,2) NOT NULL`), `line_total` (`NUMERIC(10,2) NOT NULL`)

### 11.3 Sample SQL Schema

Full executable PostgreSQL schema and sample seed data are provided in [`database/init.sql`](database/init.sql).

---

## 12. API Specifications

### 12.1 Product Service (`:8001` / `/api/products`)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/categories` | Public | List all cosmetics categories |
| `POST` | `/categories` | Admin | Create a new category |
| `DELETE` | `/categories/{id}` | Admin | Delete an unused category |
| `GET` | `/products` | Public | Search & filter products (`search`, `category`, `skin_type`, `min_price`, `max_price`) |
| `GET` | `/products/{id}` | Public | Get full product details + live stock count |
| `POST` | `/products` | Admin | Create product & initialize stock |
| `PUT` | `/products/{id}` | Admin | Update product fields |
| `DELETE` | `/products/{id}` | Admin | Soft-delete or remove product |

**Example — `POST /products` (Admin)**
```json
// Request
{
  "name": "HydraGlow Vitamin C Serum",
  "brand": "Lumiere Botanics",
  "description": "15% L-Ascorbic Acid brightening facial serum with hyaluronic acid.",
  "category_id": 1,
  "price": 28.00,
  "discount_price": 24.00,
  "ingredients": "Aqua, Ascorbic Acid, Sodium Hyaluronate, Ferulic Acid, Glycerin",
  "skin_type": "All Skin Types",
  "size_volume": "30 ml",
  "image_url": "/assets/images/serum.svg",
  "initial_stock": 40
}

// Response (201 Created)
{
  "id": 1,
  "name": "HydraGlow Vitamin C Serum",
  "brand": "Lumiere Botanics",
  "price": 28.0,
  "discount_price": 24.0,
  "available_quantity": 40
}
```

### 12.2 Inventory Service (`:8002` / `/api/inventory`)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `GET` | `/inventory` | Public/Admin | List stock records for all products |
| `GET` | `/inventory/low-stock` | Admin | List products where `quantity_available <= low_stock_threshold` |
| `GET` | `/inventory/transactions` | Admin | Retrieve stock transaction audit history |
| `GET` | `/inventory/{product_id}` | Public | Get stock availability for one product |
| `POST` | `/inventory/stock-in` | Admin | Add stock (`product_id`, `quantity`, `note`) |
| `POST` | `/inventory/stock-out` | Admin | Remove stock with negative-stock guard |
| `POST` | `/inventory/check-availability` | Service/Public | Verify sufficient stock for cart items |
| `POST` | `/inventory/deduct` | Service/Auth | Atomically deduct stock for checkout |
| `POST` | `/inventory/restore` | Service/Auth | Compensating restore if order save fails |

**Example — `POST /inventory/stock-in` (Admin)**
```json
// Request
{
  "product_id": 1,
  "quantity": 25,
  "reference_note": "Supplier shipment #PO-402"
}

// Response (200 OK)
{
  "product_id": 1,
  "quantity_available": 65,
  "low_stock_threshold": 10,
  "is_low_stock": false
}
```

### 12.3 Order Service (`:8003` / `/api/orders`)

| Method | Endpoint | Auth | Description |
|--------|----------|------|-------------|
| `POST` | `/auth/register` | Public | Register a customer account |
| `POST` | `/auth/login` | Public | Authenticate and return JWT token |
| `GET` | `/auth/me` | Authenticated | Return current user profile |
| `GET` | `/cart` | Customer | Get cart items, subtotals, and total |
| `POST` | `/cart/items` | Customer | Add item to cart (checks available stock) |
| `PUT` | `/cart/items/{product_id}` | Customer | Update item quantity |
| `DELETE` | `/cart/items/{product_id}` | Customer | Remove item from cart |
| `POST` | `/orders/checkout` | Customer | Place COD or simulated card order |
| `GET` | `/orders` | Customer | View own order history |
| `GET` | `/orders/{id}` | Customer/Admin | View single order detail |
| `GET` | `/admin/orders` | Admin | List all orders + dashboard KPIs |
| `PATCH` | `/admin/orders/{id}/status` | Admin | Update order status |

**Example — `POST /orders/checkout` (Customer)**
```json
// Request
{
  "shipping_address": "24 Rose Avenue, Sector 5, Raipur, CG 492001",
  "payment_method": "COD"
}

// Response (201 Created)
{
  "id": 101,
  "order_number": "GC-20261203-7F9A21",
  "status": "Confirmed",
  "payment_method": "COD",
  "payment_status": "Pending on Delivery",
  "total_amount": 48.0,
  "items": [
    {
      "product_id": 1,
      "product_name": "HydraGlow Vitamin C Serum",
      "quantity": 2,
      "unit_price": 24.0,
      "line_total": 48.0
    }
  ]
}
```

---

## 13. User Workflows

### 13.1 Customer Shopping & Checkout Workflow
1. Register/Login on `auth.html` → JWT saved in browser `localStorage`.
2. Browse `index.html` or filter `products.html` by category (`Skincare`), skin type (`Dry`), and max price.
3. Open `product-detail.html?id=1` to inspect ingredients, volume, and live stock count.
4. Click **Add to Cart** → Order Service validates stock via Inventory Service.
5. Adjust quantities on `cart.html` and click **Proceed to Checkout**.
6. Submit shipping details and choose `COD` or `SIMULATED_CARD` on `checkout.html` → Order confirmation displays unique order ID; past orders appear on `orders.html`.

### 13.2 Admin Inventory & Order Fulfillment Workflow
1. Log in as Admin → Navigate to `admin-dashboard.html` to view KPIs, category stock chart, and low-stock warnings.
2. Open `admin-products.html` to create or edit cosmetics SKUs.
3. Open `admin-inventory.html` to perform **Stock-In** on low-stock products or **Stock-Out** for damaged stock, and audit `inventory_transactions`.
4. Open `admin-orders.html` to advance customer orders from `Confirmed` → `Packed` → `Shipped` → `Delivered`.

---

## 14. UI/UX Requirements

- **Visual Theme:** Soft blush-rose (`#D8839B`), warm cream (`#FFFDF9`), champagne beige (`#F7EDE8`), charcoal ink (`#2B2428`), and clean sans-serif/serif typography (`Playfair Display` headings + `Inter` body).
- **11 Required Pages:**
  1. Homepage (`index.html`)
  2. Product Listing (`products.html`)
  3. Product Details (`product-detail.html`)
  4. Login & Registration (`auth.html`)
  5. Shopping Cart (`cart.html`)
  6. Checkout (`checkout.html`)
  7. Customer Order History (`orders.html`)
  8. Admin Dashboard (`admin-dashboard.html`)
  9. Product Management (`admin-products.html`)
  10. Inventory Management (`admin-inventory.html`)
  11. Order Management (`admin-orders.html`)

---

## 15. DevOps Architecture

```mermaid
flowchart LR
    DEV["Developer Push to GitHub"] --> CI["GitHub Actions CI<br/>pytest + Docker Build Check"]
    CI -->|"Images Ready"| COMP["Docker Compose<br/>Local Multi-Container Stack"]
    CI -->|"Manifests Ready"| K8S["Minikube Kubernetes Cluster"]
    K8S --> HPA["HPA (CPU > 60%)<br/>Auto-scales 1 → 5 Pods"]
    K8S --> PROM["Prometheus<br/>Scrapes /metrics"]
    LOC["Locust Stress Test"] -->|"HTTP Flood"| K8S
```

---

## 16. Docker and Containerization

- **4 Dedicated Dockerfiles:**
  - `services/product_service/Dockerfile`
  - `services/inventory_service/Dockerfile`
  - `services/order_service/Dockerfile`
  - `frontend/Dockerfile` (Nginx Alpine serving static HTML/CSS/JS + reverse proxy rules)
- **Docker Compose (`docker-compose.yml`):** Starts `postgres` (with `database/init.sql`), `product-service`, `inventory-service`, `order-service`, `frontend`, and `prometheus` on an isolated bridge network with healthchecks.

---

## 17. CI/CD Pipeline

Configured in `.github/workflows/ci.yml`:
1. **Trigger:** Runs automatically on `push` and `pull_request` to `main`.
2. **Test Job:** Sets up Python 3.12, installs dependencies, runs `pytest` covering unit, API, RBAC, inventory consistency, and checkout integration tests.
3. **Container Validation Job:** Runs `docker build` across all 4 Dockerfiles (Product, Inventory, Order, Frontend) to verify build integrity.

---

## 18. Kubernetes Deployment

Manifests located in `k8s/`:
- `namespace.yaml` (`glowcart` namespace)
- `configmap.yaml` & `secrets.yaml` (service URLs, DB connection, JWT secret)
- `postgres.yaml` (PostgreSQL Deployment + PVC/EmptyDir + Service + init ConfigMap)
- `product-service.yaml`, `inventory-service.yaml`, `order-service.yaml` (Deployments with CPU/memory requests & limits, liveness/readiness probes, ClusterIP Services)
- `frontend.yaml` (Nginx Deployment + NodePort Service exposed via Minikube)

---

## 19. Autoscaling and Monitoring

- **Horizontal Pod Autoscaler (`k8s/hpa.yaml`):** Targets `product-service`, `inventory-service`, and `order-service` (`minReplicas: 1`, `maxReplicas: 5`, target CPU utilization `60%`).
- **Prometheus (`monitoring/prometheus.yml` & `k8s/prometheus.yaml`):** Collects `glowcart_http_requests_total`, `glowcart_http_request_duration_seconds`, and Python process metrics from `/metrics` on ports `8001`, `8002`, and `8003`.
- **Locust Stress Test (`load_testing/locustfile.py`):** Simulates concurrent shoppers browsing products, checking inventory, and registering/viewing carts to trigger observable CPU spikes and HPA scaling.

---

## 20. Testing and Acceptance Criteria

| Test Type | Scope | Acceptance Criteria |
|-----------|-------|---------------------|
| **Unit & API Tests** | FastAPI routes, Pydantic models, PBKDF2/JWT auth | `100%` of pytest cases pass; invalid inputs return `422`. |
| **RBAC & Auth Tests** | Customer vs Admin endpoints | Unauthenticated requests return `401`; customer on admin route returns `403`. |
| **Inventory Consistency** | Stock-in, stock-out, concurrent/excess deduction | Stock never drops below `0`; excess deduction returns `409 Conflict`. |
| **Checkout Integration** | End-to-end cart → checkout → stock deduction → order history | Stock decreases accurately by ordered quantity; order appears in history. |
| **Docker & K8s Health** | Compose startup, K8s pods, HPA, Prometheus | All containers/pods reach `Running/Ready`; `/metrics` returns HTTP `200`. |

---

## 21. Project Scope

- **In Scope (MVP):** Auth & RBAC, 4 cosmetics categories, search & filters, product details, cart with stock validation, COD & simulated card checkout, order history, inventory stock-in/out, low-stock alerts, transaction history, admin dashboard, Docker Compose, GitHub Actions CI, Kubernetes + Minikube manifests, HPA, Prometheus, Locust.
- **Out of Scope (Future Enhancements):** Real payment gateways (Stripe/Razorpay), reviews/ratings, wishlists, promo coupons, ML recommendation engine, email/SMS alerts, multi-warehouse routing, cloud production hosting.

---

## 22. Risks and Mitigation

| Risk | Impact | Mitigation |
|------|--------|------------|
| **Partial failure during checkout** (stock deducted, order write fails) | Inventory mismatch | Order Service executes compensating `/inventory/restore` call if order creation fails. |
| **Database unavailable during local student demo** | Blocks development | SQLAlchemy layer supports PostgreSQL in Docker/K8s and seamless SQLite mode locally. |
| **High resource usage in Minikube on student laptops** | Pod scheduling delays | Lightweight Alpine/Slim images and conservative CPU requests (`100m`). |

---

## 23. Expected Outcomes

1. A polished, working cosmetics e-commerce web application ready for live academic demonstration.
2. Clear proof of microservices isolation, atomic inventory integrity, and role-based security.
3. Reproducible Docker, CI/CD, Kubernetes HPA autoscaling, and Prometheus monitoring artifacts suitable for a 15-minute technical presentation and final report.

---

## 24. Future Enhancements

- Integration with Stripe/Razorpay payment webhooks.
- Customer product reviews, star ratings, and persistent wishlists.
- Coupon & seasonal discount engine.
- MLOps demand forecasting service (predicting restock dates from `inventory_transactions`).
- Email/SMS order confirmation & low-stock notifications.
- Multi-warehouse stock allocation and managed cloud deployment (EKS/GKE).
