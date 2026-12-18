# Fieldnote

[![CI](https://github.com/Harshitha509/retail-inventory/actions/workflows/ci.yml/badge.svg)](https://github.com/Harshitha509/retail-inventory/actions/workflows/ci.yml)

Fieldnote shows a retail team which products are about to run out, and how much to reorder.

## The problem

Store managers often find out about a stockout when a customer asks for something that isn't on the shelf. By then it's too late. If the supplier needs two weeks, the shelf stays empty for two weeks.

The information needed to see it coming usually exists. Stock levels are in one file, sales are in another, and supplier lead times are in a third. Nobody has time to join them by hand every morning.

I built Fieldnote to do that join. It loads the files, works out how many days of stock each product has left, and compares that with how long the supplier takes to deliver. If the stock will run out first, the product goes on a reorder list.

All the data is synthetic. I generate it with a fixed seed, so you'll see the same products and sales that I do.

## Who uses it

There are four roles. Each one exists because someone has a different decision to make.

| Role | What they decide |
| --- | --- |
| Inventory manager | What to reorder first, and whether the recorded stock needs correcting |
| Data engineer | Whether today's files loaded properly, and which rejected rows to fix |
| Viewer, such as a store manager | Which products in the store are at risk this week |
| Admin | Who gets access, and who changed what |

The rules are simple on purpose. A product is critical when its stock won't last as long as the supplier's lead time. It's high risk when it would last, but with less than five days to spare. Each reorder suggestion says why it was made.

## Results I measured

I ran the pipeline twice on an empty PostgreSQL database, using the CSV files in this repo. This was on my laptop on 18 December 2026.

| | First run | Second run, same files |
| --- | --- | --- |
| Rows read | 17,035 | 17,035 |
| Rows inserted | 17,035 | 0 |
| Rows skipped as identical | 0 | 17,035 |
| Rows rejected | 0 | 0 |

The second run is the one I care about. Loading the same files again adds nothing, so a repeated run can't double the sales figures.

Speed depends on what else my laptop is doing. With Docker and other apps running, the measurement script took about 21 to 40 seconds a run. Runs started from the app itself, inside Docker, took about 16 to 25 seconds.

The first run opened 23 reorder recommendations. Of the 100 products, 9 were critical and 3 were high risk.

On 19 December 2026, all 84 backend tests and both frontend tests passed. Two frontend tests is not many. They only cover currency and date formatting.

The runs behind these numbers, with the commands and machine details, are in [docs/verified_metrics.json](docs/verified_metrics.json). To repeat the pipeline measurement, run [benchmarks/measure_pipeline.py](benchmarks/measure_pipeline.py) against an empty, migrated database.

## Screenshots

![Overview page with risk counts and the sales trend](docs/screenshots/overview.png)

![Products at risk, with the reason for each](docs/screenshots/stockout-intelligence.png)

![Open reorder recommendations](docs/screenshots/replenishment.png)

![A repeated pipeline run with every row skipped](docs/screenshots/data-operations.png)

## What I fixed after auditing my own project

Before sharing this project, I audited it as if someone else had written it. The code mostly worked on my machine. Several things would not have worked on yours.

The migrations failed on an empty database. My first migration built its tables from the current models, so it clashed with later ones. A later one refused to run unless the product catalogue was already there. That's easy to miss when your own database already has data in it. I fixed both and added a test that starts from nothing.

The 30-day sales window covered 31 days. The query included both end dates but still divided by 30, so demand came out slightly high and extra products landed on the reorder list. I fixed the query and added a test that counts the days.

The demo data went stale. The app looked at the last 30 days from today, but the sample sales stop on 24 November 2026. A month later it would have shown no sales and no recommendations. The demo now counts back from the latest sale, and the header shows that date. Production still counts back from today, and the app won't start there with the demo setting.

The login tests had once hung on Windows, with no clear reason. I couldn't make it happen again by rerunning them. Then I blocked loopback network connections on purpose, and the tests stalled at exactly the same point. Python needs loopback to start its event loop on Windows, so the app code wasn't the cause. I can't prove that's what happened the first time, but it matches. Pytest now prints a stack trace if a test stalls.

I also threw out the performance and test numbers I used to quote, because I had nothing saved to back them up. The ones above replace them.

## How it fits together

```mermaid
flowchart LR
  CSV[Four source CSV files] --> V[Validate and transform]
  V --> P[Transactional pipeline]
  P --> DB[(PostgreSQL)]
  DB --> API[FastAPI analytics and security]
  API --> UI[React Fieldnote dashboard]
```

The backend is FastAPI with SQLAlchemy, Alembic and PostgreSQL 16. The frontend is React and TypeScript, built with Vite and served by Nginx.

The pipeline reads suppliers, products, sales and inventory, and checks every row. It saves the retail data and the recommendations in one transaction, so a failed load leaves neither half done. A PostgreSQL advisory lock stops two runs from overlapping.

## Run it yourself

You need Git and Docker Desktop. The commands are for PowerShell.

```powershell
git clone https://github.com/Harshitha509/retail-inventory.git
cd retail-inventory
Copy-Item .env.example .env
notepad .env
```

In `.env`, replace `replace-with-a-unique-local-password` with your own password. It appears twice, in `POSTGRES_PASSWORD` and in `DATABASE_URL`, and both must match. Use only letters and numbers, because some symbols need encoding inside a URL.

```powershell
docker compose up --build -d
docker compose exec api alembic upgrade head
docker compose exec api python -m app.bootstrap_admin
```

The last command asks for an email, a name and a password of at least 12 characters. It creates the first admin and only works once.

Now open http://localhost:5173 and sign in. The dashboard is empty until you load the data. Go to Data Operations and choose **Run pipeline**. You can start up to three runs an hour.

To try the other roles, create the demo accounts:

```powershell
docker compose exec api python -m app.provision_demo_users
```

This prints a temporary password for each account, once. Each account must change it at first sign-in.

To stop everything, run `docker compose down`. Your data stays in a Docker volume. If you've run an older copy of this project, that volume keeps its old password, so your `.env` has to match it.

## Limitations

- The data is synthetic. The prices are plausible, but they aren't market prices.
- The recommendations are rules based on recent sales and lead times. They don't forecast, and they know nothing about seasons or promotions.
- You can't approve or close a recommendation in the app. They only change when the pipeline runs, so correcting a stock count doesn't update the reorder list straight away.
- Pipeline runs happen inside the API process. If the API restarts during a run, that run is lost and has to be started again.
- It isn't deployed anywhere. I've only run it locally and in CI.

## What I'd do next

I'd move pipeline runs to a separate worker with a queue, so a restart can't lose one. Then I'd let inventory managers approve or dismiss a recommendation, because that's the decision the tool is meant to support. After that I'd make repeat loads faster. The loader looks up every row one at a time, even when nothing has changed. I'd also write frontend tests for the main pages.

---

The rest of this file is reference detail.

## Configuration

Compose reads `.env`. These two settings behave differently in development and production:

| Setting | Development default | Production |
| --- | --- | --- |
| `SALES_WINDOW_END` | `latest_sale`: windows end on the newest sale in the database | Must be `today` |
| `PUBLIC_READ_API` | `true`: anyone can read the retail data through the API | Must be `false`: any signed-in role |

Public reads are a deliberate demo choice, made because the data is synthetic. The dashboard itself always needs a login.

With `APP_ENV=production`, the app refuses to start unless it has a PostgreSQL database with a non-demo password, `sslmode=verify-full`, `COOKIE_SECURE=true`, HTTPS origins in `CORS_ORIGINS`, and `DEBUG=false`. A real deployment would also need HTTPS in front, managed secrets, backups and monitoring.

Compose only opens its ports to your own machine. It mounts `data/` read-only into the API container, which runs as a non-root user.

## Data and pipeline

The four CSVs are already in `data/`. To generate the same files again:

```powershell
python backend/app/generate_data.py --out data --seed 42 --products 100 --days 180 --reference-date 2026-11-24
```

This also writes `data/pricing_map.csv`, which Git ignores. The reference copy is `docs/native-inr-pricing-map.csv`. Prices are in Indian rupees, and each sale total is quantity times unit price.

The pipeline checks columns, required values, dates, money, references between files, and duplicates. Rejected rows are reported with the file, row, field and reason. If a row has the same ID as a stored record but different values, the pipeline rejects it and keeps the stored record.

Uploading a single CSV through the API works differently. An uploaded row overwrites the stored record with the same ID. Uploads and pipeline files are limited to 50 MiB and 250,000 rows each.

Migration `0006_native_inr_prices` reprices databases that were loaded with the project's old prices. A fresh setup gets the rupee prices from the CSVs, and on an empty database that migration only changes column types.

## Security

Sessions are stored in the database, and the browser holds an opaque token in an HttpOnly cookie. Passwords are hashed with Argon2. Every change made by a signed-in user needs a CSRF token and the right role, checked on the server. Logins, uploads and pipeline runs are rate limited.

Admin actions, sign-ins, stock edits and data loads are written to an audit log. The app never edits or deletes those entries, but someone with direct database access could.

| Endpoint | Who can use it |
| --- | --- |
| `GET /health` | Anyone |
| `GET /products`, `/inventory`, `/inventory/risks`, `/sales/summary`, `/sales/trends`, `/replenishment/recommendations`, `/analytics/overview` | Anyone when `PUBLIC_READ_API=true`, otherwise any signed-in role |
| `POST /auth/login` | Anyone, rate limited |
| `GET /auth/me`, `POST /auth/logout`, `POST /auth/change-password` | Any signed-in role |
| `GET /pipeline/status`, `/pipeline/history` | Any signed-in role, summary only |
| `GET /pipeline/runs/{id}`, and its `/validation` and `/errors` | Admin, data engineer |
| `POST /pipeline/run`, `POST /ingestion/{dataset}` | Admin, data engineer |
| `PUT /inventory/{product_id}` | Admin, inventory manager |
| `/users` and `/audit-logs` | Admin |

The interactive API docs are at http://localhost:8000/docs.

## Development and tests

You need Python 3.12 and Node 22. From the repo folder:

```powershell
pip install -r backend/requirements-dev.txt
python -m pytest -q
cd frontend
npm ci
npm test
npm run build
```

Most backend tests use temporary SQLite databases. The migrations only support PostgreSQL, so their two tests are skipped unless `TEST_POSTGRES_URL` points to a server where the user can create databases. CI runs everything against PostgreSQL 16.

To work on the frontend, keep the Compose database and API running, stop the web container with `docker compose stop web`, and run `npm run dev` in `frontend`. The dev server only listens on your own computer.
