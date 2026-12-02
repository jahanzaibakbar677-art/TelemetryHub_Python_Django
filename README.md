# TelemetryHub

An IoT device management and telemetry analytics platform. Devices register,
authenticate with an API key, and submit sensor readings (temperature,
humidity, pressure, or custom metrics); the platform stores them in a
PostgreSQL/TimescaleDB time-series table, aggregates them, and raises
threshold-based alerts.

> **Honest status note:** this project was built in an environment with no
> Django/PostgreSQL-client Python packages installed and no network access to
> install them, so the application code itself has never been executed here.
> See [`PROJECT_REPORT.md`](./PROJECT_REPORT.md) for exactly what was and
> wasn't verified, and how.

## Architecture

```
config/            Django project settings, URLs, Celery app
apps/
  accounts/        Custom User model (role-based), JWT auth, registration
  devices/         Device + Project CRUD, hashed API keys, device auth
  telemetry/       TelemetryReading model (TimescaleDB hypertable), ingestion,
                    date-range queries, Celery batch-ingest task
  analytics/       Aggregation (avg/min/max, hourly/daily buckets, device
                    comparison), AlertRule/Alert models, periodic-summary and
                    alert-generation Celery tasks
  health/          Device health-state computation, missing-interval
                    detection, inactive-device Celery task
  common/          Shared pagination, consistent error envelope, request-size
                    limit + structured-logging middleware, permissions
scripts/
  generate_sample_telemetry.py   Reproducible sample dataset generator
  verify_schema_with_postgres.py Real schema verification against PostgreSQL
  schema_verification.sql        Hand-translated DDL used by the above
sample_data/       Generated sample devices + telemetry CSVs
```

## Tech stack

Python, Django, Django REST Framework, PostgreSQL + TimescaleDB, Celery,
Redis, pytest/pytest-django, drf-spectacular (OpenAPI), Docker Compose.

## Core functionality

- **Auth & access control** — registration, JWT login (`djangorestframework-simplejwt`),
  admin/user roles, device ownership checks, PBKDF2 password hashing.
- **Device management** — register/update/list/deactivate devices, assign to
  projects, metadata/type/location fields, last-seen tracking, hashed API keys
  (shown once at issuance, like a password).
- **Telemetry ingestion** — single and batch (`POST .../ingest/` and
  `.../ingest/batch/`) REST endpoints, temperature/humidity/pressure/custom
  metrics, idempotency-key-based duplicate rejection enforced by a database
  unique constraint (race-safe via `bulk_create(ignore_conflicts=True)`),
  per-device or per-user authentication.
- **Time-series storage** — `TelemetryReading` is a TimescaleDB hypertable
  partitioned on `recorded_at`, with a 90-day retention policy and indexes for
  device+time and metric+time lookups.
- **Analytics** — avg/min/max/count, hour/day bucketed aggregation, per-device
  historical reports, threshold-based `AlertRule`/`Alert`, cross-device
  comparison, paginated throughout.
- **Background processing** — Celery tasks for async batch ingestion, hourly
  summary rollups, and alert-rule evaluation, all with retry/backoff and
  idempotent writes (`update_or_create`, cache-based dedup locks).
- **Device health monitoring** — healthy/degraded/inactive/unknown state
  machine based on `last_seen_at` and each device's own expected report
  interval, missing-interval detection, append-only health-event log, and a
  periodic Celery task that updates device status.
- **Security & reliability** — scoped DRF throttling (ingest/analytics/auth),
  serializer-level input validation, a request-body-size-limit middleware,
  ownership-based authorization everywhere, secrets only via environment
  variables (`.env`, never committed), structured JSON logging, a single
  consistent `{"error": {...}}` response shape for every failure, and
  `transaction.atomic()` around multi-step writes.

## Running it (not yet executed in this environment — see PROJECT_REPORT.md)

```bash
cp .env.example .env            # edit secrets first
docker compose up --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py seed_data   # realistic demo data
```

API docs: `GET /api/v1/docs/` (Swagger UI over the drf-spectacular schema).

## Sample / seed data

`scripts/generate_sample_telemetry.py` deterministically generates (seed=42)
10 devices and 1,920 telemetry readings over 48 hours into `sample_data/`.
`apps/telemetry/management/commands/seed_data.py` loads that CSV data into
the database (users, devices, API keys, alert rules, readings) through the
same `ingest_readings()` path the API uses, so it exercises real idempotency
logic rather than a bulk INSERT that bypasses it.

## Testing

```bash
pytest                 # 60 tests across accounts/devices/telemetry/analytics/health/common
ruff check .            # 0 issues
```

See `PROJECT_REPORT.md` for which of these have actually been executed here.
