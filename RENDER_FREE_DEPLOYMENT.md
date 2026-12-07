# GlowCart — Render Free Deployment (Approach A)

This deployment runs the existing Product, Inventory, and Order FastAPI apps as
three mounted FastAPI sub-applications in **one Uvicorn process**. The existing
frontend is served by the same app. PostgreSQL is hosted on Neon.

The original `docker-compose.yml`, individual service Dockerfiles, Kubernetes
manifests, Prometheus configuration, and local `run_local.py` are retained for
local development and project demonstrations.

## 1. What changed

New/updated deployment files:

- `Dockerfile.render` — builds one image containing the existing application.
- `run_render.py` — mounts the existing APIs at `/api/products`,
  `/api/inventory`, and `/api/orders`, and serves the frontend.
- `requirements.render.txt` — runtime-only Python dependencies.
- `.dockerignore` — excludes local databases, Git history, caches and tests
  from the Docker build context.
- `render.yaml` — optional single-service Free Blueprint definition. You do
  not need Blueprint to deploy manually.

The original `docker-compose.yml` is unchanged.

## 2. Create the Neon database

1. Create a PostgreSQL project at https://neon.com/.
2. Copy its **pooled** connection string, if available.
3. Use the connection string as Render's `DATABASE_URL`.
4. Keep the `sslmode=require` parameter.

The app's existing `shared/seed.py` calls `ensure_schema()` during startup.
For PostgreSQL, `shared/db.py` reads and executes `database/init.sql`, then
loads the initial categories, products, inventory, and demo accounts. You do
not need to run `init.sql` manually for this deployment.

## 3. Push the updated files to GitHub

Add/commit/push the deployment files to the repository's `main` branch.
Do not commit `.env` files, real secrets, or a production database URL.

## 4. Create one Render Web Service manually

1. Open https://dashboard.render.com/.
2. Select **New + → Web Service**.
3. Connect the GlowCart GitHub repository.
4. Set:
   - Name: `glowcart`
   - Branch: `main`
   - Runtime: Docker
   - Dockerfile Path: `./Dockerfile.render`
   - Docker Context: `.`
   - Instance Type: **Free**
   - Health Check Path: `/health`
5. Add the environment variables below.
6. Click **Deploy Web Service**.

Do not choose Starter or another paid instance.

## 5. Required Render environment variables

| Key | Value |
| --- | --- |
| `DATABASE_URL` | Neon PostgreSQL pooled connection string |
| `JWT_SECRET` | A newly generated long random secret |
| `INTERNAL_SERVICE_KEY` | A separate newly generated random secret |

Render supplies `PORT` automatically. Do not hardcode a different public port.

Generate secrets locally with Python:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Run it twice: once for `JWT_SECRET` and once for `INTERNAL_SERVICE_KEY`.
Do not reuse the example development secrets from `docker-compose.yml`.

## 6. Test after deployment

Open these URLs using your actual Render hostname:

- `/` — storefront
- `/health` — combined app health
- `/api/products/health` — Product API health
- `/api/inventory/health` — Inventory API health
- `/api/orders/health` — Order API health
- `/api/products/categories` — categories
- `/api/products/products` — product catalog
- `/api/inventory/inventory` — inventory

Demo accounts seeded by the existing project:

- Admin: `admin@glowcart.com`
- Customer: `ananya@glowcart.com`

For a public demo, change/remove seeded passwords before using real customer data.
The card checkout is simulated; do not enter real payment-card information.

## 7. Important free-tier limitations

- Render Free web services spin down after 15 minutes without inbound traffic;
  the first request after sleeping can take about a minute to wake the service.
- Render Free services have ephemeral filesystems. This deployment uses Neon
  for persistent PostgreSQL data, not the local `glowcart.db`.
- Render Free has a shared monthly instance-hour allowance. One service is
  much more practical than four separate free services.
- Neon Free has compute, storage, and network quotas; monitor its usage.
- This one-service deployment preserves separate FastAPI modules and API
  prefixes, but it is **not** three independently scalable cloud services.
  Keep Docker Compose and Kubernetes for demonstrating independent services,
  HPA, Prometheus, and Locust locally.

## 8. Local development remains unchanged

Continue using:

```powershell
docker compose up --build
```

or:

```powershell
python run_local.py
```

The new Render entrypoint is separate and does not replace `run_local.py`.
