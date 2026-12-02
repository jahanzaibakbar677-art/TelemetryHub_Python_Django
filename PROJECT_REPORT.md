# TelemetryHub — Project Report

## What this is

A Django/DRF backend for IoT device management and telemetry analytics:
auth & roles, device registration with hashed API keys, single/batch
telemetry ingestion with idempotency, TimescaleDB-backed time-series storage,
aggregation/alerting analytics, Celery background processing, and device
health monitoring. Full spec in the original request; this report covers
what was built and, honestly, what could and couldn't be verified here.

## Environment constraints (read this first)

This sandbox has:
- Python 3.13, **no network access** to PyPI (`pip`/`uv` both fail with DNS
  resolution errors against `pypi.org`; confirmed, not retried repeatedly
  per instructions) and no pre-installed Django, DRF, Celery, redis-py, or
  psycopg2. **Django itself has never been imported or run in this
  environment.**
- A real, running **PostgreSQL 16** server (`pg_ctlcluster 16 main start`
  succeeded) — but the `timescaledb` extension is **not installed**
  (`pg_available_extensions` returns zero rows for it), and there's no
  network access to install it.
- A real **Redis 7.0.15** server binary, startable and genuinely responding
  to `PING`/`SET`/`GET` via `redis-cli` — but no `redis-py`/`celery`/
  `django-redis` Python packages, so nothing Python-side was exercised
  against it.
- No `device_bash` this session (file staging/commit to the user's machine
  only) and no Docker daemon (`docker ps` fails: socket not found), so the
  Dockerfile/Compose stack has not been built or run either here or on the
  user's machine.

This mirrors several earlier backend projects in this portfolio
(SubscriptX/NestJS, WebhookForge/Rails, SearchCore/Rust) where the target
language's package ecosystem wasn't reachable from this sandbox. Per the
project's own instructions, PostgreSQL was used wherever real verification
was possible, TimescaleDB-specific functionality is clearly flagged as
unverified below, and nothing is reported as "passed" that didn't actually
run.

## What was ACTUALLY verified (real, executed)

1. **Every one of the 88 Python files (~3,226 lines) parses with zero syntax
   errors** — verified with `python3 -I -m py_compile` on every file.
2. **`ruff check .` reports zero issues** and **`ruff format .`** was applied
   project-wide (both tools are installed and ran for real; see
   `pyproject.toml` for the one intentional rule exclusion — `RUF012`, which
   is a false positive for Django `Meta` classes).
3. **The relational schema was validated against a real PostgreSQL 16
   server.** `scripts/schema_verification.sql` is a hand-translated
   equivalent of what `manage.py migrate` would produce from
   `apps/*/migrations/*.py` (same tables, columns, foreign keys, unique
   constraints, indexes) — it was applied with `psql -f` and every
   `CREATE TABLE`/`CREATE INDEX` succeeded.
4. **A reproducible sample dataset was generated and loaded for real.**
   `scripts/generate_sample_telemetry.py` (seed=42, pure stdlib) produced 10
   devices and **1,920 telemetry readings** into `sample_data/`.
   `scripts/verify_schema_with_postgres.py` then, against the real
   PostgreSQL server:
   - bulk-loaded all 1,920 rows via `COPY` — **1,920 rows loaded**;
   - re-inserted the identical rows via `INSERT ... SELECT ... ON CONFLICT
     DO NOTHING` — **0 rows were inserted** (duplicates correctly rejected)
     and the table count stayed at exactly 1,920, proving the
     `(device_id, recorded_at, idempotency_key)` unique constraint;
   - ran the same aggregation shapes the Django ORM code in
     `apps/analytics/services.py` expresses, as raw SQL: per-device
     avg/min/max/count, hour-bucketed aggregation, a date-range filter, and a
     cross-device comparison — all returned correct, sane results (e.g.
     device 3 and device 4 — the two seeded `temperature`-metric devices —
     compared with averages 24.53°C and 22.58°C over 192 readings each).
5. **Redis itself runs and responds for real**: `redis-server
   --daemonize yes` + `redis-cli ping/set/get` round-tripped successfully.
   (No Python client was available to test Django's cache/Celery-broker
   usage of it — see Limitations.)
6. **`docker-compose.yml` is valid and fully resolves**: `docker compose
   config` (with `.env.example` copied to `.env`) printed the fully
   interpolated, merged configuration for all 5 services with no errors.
   The stack itself was not built/run (no Docker daemon here).

## What was written but NOT executed

- **The Django application itself** — no `manage.py migrate`, `runserver`,
  `shell`, or management command has ever run, because Django isn't
  installed and can't be installed here. This includes `seed_data`.
- **The 60 pytest tests** (`apps/accounts/tests/test_accounts.py` — 7,
  `apps/devices/tests/test_devices.py` — 10,
  `apps/telemetry/tests/test_ingestion.py` — 12,
  `apps/telemetry/tests/test_timeseries.py` — 4,
  `apps/analytics/tests/test_analytics.py` — 10,
  `apps/health/tests/test_health.py` — 11,
  `apps/common/tests/test_common.py` — 6) were written against real
  Django/DRF/pytest-django APIs and reviewed carefully for correctness, but
  **have never actually been run** — `pytest-django` needs Django, which
  isn't installed. They are not claimed as passing.
- **TimescaleDB-specific behavior**: `apps/telemetry/migrations/
  0002_timescale_hypertable.py`'s `CREATE EXTENSION timescaledb`,
  `create_hypertable()`, and `add_retention_policy()` calls have never run
  against a real TimescaleDB instance (the extension isn't available in this
  sandbox's plain PostgreSQL 16 install). The constraint design (partitioning
  column included in the unique constraint, as TimescaleDB requires) was
  followed, but hypertable creation itself is unverified.
- **Celery/Redis integration from Django** — `process_telemetry_batch`,
  `calculate_periodic_summaries`, `generate_alert_notifications`, and
  `detect_inactive_devices` were written and reviewed, but no Celery worker
  has ever executed them (would require `celery` installed, which it isn't).
- **The Docker image build and the full `docker-compose up` stack** — not
  built or run (no Docker daemon in this sandbox, and no `device_bash` to
  build on the user's machine this session).
- **A performance/load test for bulk ingestion and time-range queries** was
  not produced as actual measured numbers, since it would require either the
  real API running (needs Django) or would otherwise just be restating the
  raw-SQL COPY/query timings from step 4 above, which are not representative
  of the real HTTP+DRF+ORM path. Rather than fabricate numbers, this is
  called out here as not done.

## Technology stack actually used

Python 3.13 (sandbox) / Python 3.12 (Docker image), Django 5.0, Django REST
Framework 3.15, djangorestframework-simplejwt, PostgreSQL 16 +
TimescaleDB (extension unverified here), Celery 5.4, Redis 7, django-redis,
drf-spectacular, django-environ, django-filter, pytest/pytest-django, ruff,
Docker Compose.

No component of the originally requested stack was silently swapped for a
different one (e.g. SQLite was never substituted for PostgreSQL) — see
`config/settings.py`, which only configures PostgreSQL.

## Limitations, in one list

- Django/DRF/Celery have never been imported or run in this environment.
- The 60 written tests are unexecuted.
- TimescaleDB hypertable/retention-policy SQL is unexecuted (extension
  unavailable).
- Celery task execution against a real broker is unexecuted.
- The Docker build/stack is unexecuted.
- No real HTTP-level performance benchmark exists; none is claimed.

What **is** real: every file is syntactically valid, lint-clean, and the
entire relational schema plus its key constraints and query shapes were
proven against a genuine PostgreSQL 16 server using a real, reproducible
1,920-row dataset.

## Delivery

- Project folder: `Backend_Projects/10_TelemetryHub_Python_Django/`
- ZIP backup: `Backend_Projects/10_TelemetryHub_Python_Django.zip`
- Tracker: one row added to `Software_Engineering_Portfolio_Tracker.xlsx`
  (Project ID 66, Category "Backend 09"), formatted per
  `TRACKER_FORMATTING_STANDARD.md`, all prior rows/sheets/formulas preserved.
