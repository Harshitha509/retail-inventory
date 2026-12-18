# Fieldnote | Retail Inventory Intelligence

[![CI](https://github.com/Harshitha509/retail-inventory/actions/workflows/ci.yml/badge.svg)](https://github.com/Harshitha509/retail-inventory/actions/workflows/ci.yml)

A demonstration retail inventory intelligence application for catalog health, sales velocity, stockout risk and replenishment. The current catalog and activity are synthetic and stored in PostgreSQL; they do not describe a real retailer, supplier or business location.

## Business and display context

- Default operating context: Bengaluru, Karnataka, India (no street address is asserted).
- Display locale: `en-IN`; dates use `DD/MM/YYYY`, timestamps use 12-hour time in `Asia/Kolkata`.
- The generator now emits synthetic product prices and sales totals directly in INR. Category, product type and package-size assumptions determine one canonical price per product, and generated sales totals equal quantity multiplied by that price. The checked-in CSVs already contain these INR prices, so a fresh setup gets INR data directly. The repricing in migration `0006_native_inr_prices` is only for databases loaded with the old prices; on an empty database it changes the money column types and nothing else. The catalogue is illustrative, not a live-market price feed.
- The frontend uses shared `en-IN`/INR formatting utilities in `frontend/src/formatters.ts`, including lakh/crore digit grouping.

## Stack and architecture

- React 18, TypeScript, Vite and Recharts frontend.
- FastAPI API, SQLAlchemy ORM, PostgreSQL primary database, Alembic migrations and Argon2 password hashing.
- SQLite is supported only as a local/test fallback. Alembic migrations are PostgreSQL-only; the tests create their SQLite schema directly from the models.

```mermaid
flowchart LR
  CSV[Four source CSV files] --> V[Validate and transform]
  V --> P[Transactional pipeline]
  P --> DB[(PostgreSQL)]
  DB --> API[FastAPI analytics and security]
  API --> UI[React Fieldnote dashboard]
```

Entities use primary and foreign keys between suppliers, products, sales and inventory. Product prices and sales revenue use fixed-precision `Numeric(14,2)` INR storage. Inventory valuation and replenishment estimates are derived from the canonical product price. Common product, date, role, status and relationship lookups have indexes. The pipeline extracts, validates, transforms labels and loads records; identical primary-key rows are skipped, conflicts are rejected, and retail writes plus recommendation updates commit atomically. Pipeline history, stage data and non-secret audit events are persisted. A PostgreSQL advisory lock prevents overlapping pipeline executions; SQLite uses an in-process lock.

## Database and local setup

PostgreSQL is the primary database. In local development, file-based SQLite is used only when `DATABASE_URL` is omitted. The migrations do not run on SQLite, so use PostgreSQL for any setup that follows the steps below. The application does not create or migrate its production schema on startup. Compose reads a private `.env` file; copy `.env.example` and replace its placeholder password before starting the stack.

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose exec api alembic upgrade head
docker compose exec api python -m app.bootstrap_admin
```

Open `http://localhost:5173`, sign in with the administrator account you just created, and start a pipeline run from Data Operations to load the sample data. Compose mounts `data/` read-only into the API container at `/data` and sets `PIPELINE_SOURCE_DIR` to match. The API container runs as a non-root user.

Replace the placeholder password in `.env` before starting Compose. For an already-initialized `pgdata` volume, use the database name, role and password that volume currently has; PostgreSQL's `POSTGRES_*` values do not alter roles in an existing volume. Set `DATABASE_URL` to match that existing role. Do not delete the volume or assume this configuration change rotates its password. The frontend is served on `http://localhost:5173`. `bootstrap_admin` is one-time and refuses to add an administrator if one already exists. To run the API outside Compose, start PostgreSQL separately and set `DATABASE_URL` to a localhost PostgreSQL URL in that PowerShell session before applying migrations and starting Uvicorn. Configure secrets only in `.env` or an external secret manager; encode special URL characters in database passwords. Production requires PostgreSQL, a non-demo password, `COOKIE_SECURE=true`, explicit HTTPS CORS origins, `DEBUG=false`, and database `sslmode=verify-full` (with a trusted CA configured for libpq).

In a second terminal:

For frontend-only development, use a second terminal with `cd frontend; npm run dev`. The UI defaults to `http://localhost:5173`, API to `http://localhost:8000`, and OpenAPI docs to `/docs`.

## Authentication and roles

Public registration is disabled. Browser sessions use opaque credentials in HttpOnly cookies, server-side PostgreSQL session records, CSRF checks for mutations, session expiry and invalidation. Passwords are Argon2 hashes; plaintext passwords and session credentials are never returned by user APIs. A user required to change a temporary password can access only the necessary session/password-change flow until the change succeeds. PostgreSQL-backed rate-limit records are shared across API workers; login failures are limited per client address, pipeline submissions per account, and uploads per account. These limits require migration `0005_rate_limit_events`.

| Role | Permissions |
| --- | --- |
| ADMIN | User and audit administration, ingestion, pipeline, inventory updates |
| DATA_ENGINEER | CSV ingestion and pipeline runs |
| INVENTORY_MANAGER | Inventory updates |
| VIEWER | Read-only |

By default in development, anyone can read the product, inventory, sales, recommendation and analytics endpoints without signing in. This is a deliberate demo choice, made because all the data is synthetic. Set `PUBLIC_READ_API=false` to require a signed-in user of any role. Production defaults to `false` and refuses to start with `true`. The dashboard itself always requires login. Pipeline status and summary history require an authenticated session; detailed runs, validation and row-level errors require ADMIN or DATA_ENGINEER. User and audit endpoints are ADMIN-only. All mutations require the specified backend role and CSRF validation; frontend visibility is not the access control. Users with a forced password change cannot call protected operational endpoints directly.

An active administrator can provision the three role-demo accounts after deployment:

```powershell
cd backend
python -m app.provision_demo_users
```

The command creates only missing `.demo@retail.local` accounts, hashes randomly generated temporary passwords, requires password change on first login, and prints newly generated passwords once. Existing accounts (including their roles and hashes) remain untouched. Re-running prints no credentials. Preserve the output securely for the administrator; it is not recoverable from the database.

Audit events omit passwords, password hashes, session and CSRF tokens, and environment secrets. Normal application APIs provide append-only behavior. A database owner or administrator can still alter database rows directly; database-level immutability requires separately managed privileges, backups and/or external immutable log storage.

## Data ingestion and pipeline

The four pipeline CSVs are committed in `data/`, so this step is optional. To regenerate them exactly (this overwrites same-named CSVs in the chosen output folder):

```powershell
python backend/app/generate_data.py --out data --seed 42 --products 100 --days 180 --reference-date 2026-11-24
```

The inputs are `suppliers.csv`, `products.csv`, `sales.csv` and `inventory.csv`; generation also emits `pricing_map.csv` (gitignored in `data/`; the reference copy is `docs/native-inr-pricing-map.csv`), which records each synthetic product's category, subtype, package size and native INR unit price. Generate with a fixed seed and reference date for reproducibility. Pantry, beverage, home-care, personal-care and snack price bands are documented in `backend/app/generate_data.py`; they are plausible synthetic assumptions, not verified current market prices. Each generated sales total uses its product's canonical INR price. The API ingestion route accepts CSV uploads for the four datasets; the pipeline reads the fixed filenames from `PIPELINE_SOURCE_DIR` (default project `data`). Validation covers schemas, required values, dates, monetary precision/ranges, foreign keys and duplicates. Since the sales schema has no transaction-specific unit price, ingestion does not compare historical revenue totals with today's product price. Rejection details include dataset, source row, field and reason. Direct uploads and pipeline source files are limited to 50 MiB and 250,000 rows per dataset. API monetary values are already INR and are returned without exchange-rate conversion.

Pipeline reports distinguish rows extracted, valid rows, inserted, identical rows skipped, updated (currently zero; updates are not supported by the pipeline) and rejected. `SALES_WINDOW_END` sets where sales windows end. `latest_sale` (the default outside production) ends them on the newest sale in the database, so the fixed demo data gives the same results on any date. `today` (the production default) ends them on the current date, and production startup fails if any other value is set. The overview and sales summary endpoints return `data_as_of` (newest sale date) and `window_end`, and the dashboard header shows the data date, so a stalled sales feed stays visible in either mode.

Recommendation rules use recent sales velocity, lead time and safety-stock assumptions; they are deterministic heuristics rather than machine learning.

## API surface and access policy

| Endpoint group | Policy |
| --- | --- |
| `POST /auth/login` | Public; generic failures and rate limited |
| `POST /auth/logout`, `POST /auth/change-password` | Authenticated session + CSRF |
| `GET /auth/me` | Authenticated |
| `GET /users`, `/audit-logs` | ADMIN |
| `POST /users`, `PATCH /users/{id}`, `POST /users/{id}/reset-password` | ADMIN + CSRF |
| `GET /health` | Public |
| `GET /products`, `/inventory`, `/inventory/risks`, `/sales/summary`, `/sales/trends`, `/replenishment/recommendations`, `/analytics/overview` | Public read-only when `PUBLIC_READ_API=true` (development default); otherwise any signed-in role |
| `GET /pipeline/status`, `/pipeline/history` | Authenticated; summary fields only |
| `GET /pipeline/runs/{id}` and its `/validation` and `/errors` resources | ADMIN or DATA_ENGINEER |
| `POST /ingestion/{dataset}`, `POST /pipeline/run` | ADMIN or DATA_ENGINEER + CSRF |
| `PUT /inventory/{product_id}` | ADMIN or INVENTORY_MANAGER + CSRF |

## Tests and performance

```powershell
pip install -r backend/requirements-dev.txt
python -m pytest -q
cd frontend
npm test
npm run build
```

Backend pipeline tests use isolated SQLite databases and temporary CSVs. They do not use the development retail database. The migration tests need PostgreSQL and are skipped unless `TEST_POSTGRES_URL` points to a server where the role can create databases; each test creates and drops its own temporary database. CI runs them against PostgreSQL 16. On Windows, the API tests need loopback sockets: if security software or a sandbox blocks them, the first API test stalls, and pytest prints the stack after 60 seconds. Frontend pages are lazy-loaded to keep the login/shell bundle smaller; Vite reports actual emitted chunk sizes during build. Benchmark scripts in `benchmarks/` measure the running app and export CSV/JSON results; they do not contain fabricated measurements.

## Credential rotation and deployment

If a real database password was previously used with the demo configuration, change it in PostgreSQL, then update `POSTGRES_PASSWORD` and `DATABASE_URL` in the private `.env` (or your secret manager) and restart the services. The application does not rotate credentials. No Git history is present in this workspace, so check the actual repository history before publishing.

Compose ports bind to loopback for local demonstration. For public deployment, terminate HTTPS at a trusted reverse proxy, keep PostgreSQL private, set the production environment requirements above, configure certificate verification, and use protected secret storage and backups. Never publish `.env`.

## Limitations

- The INR exchange value is a dated display reference. This synthetic demo is not suitable for accounting or tax reporting.
- The demo credentials are temporary; change each password at first sign-in.
- Application audit APIs are append-only, but this does not protect against a privileged database operator. PostgreSQL rate limiting is shared across workers but depends on the latest migration.
- Secure deployment still requires HTTPS, secret management, database backups and monitoring.
