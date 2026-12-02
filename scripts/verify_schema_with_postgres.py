#!/usr/bin/env python3
"""Real, executed verification of the TelemetryHub data model against a real
PostgreSQL 16 server (psycopg2/Django are not installed in this sandbox, so
this uses only the stdlib `subprocess` + `psql` to stay honest about what
actually ran -- see PROJECT_REPORT.md).

What this script actually does (and the user can re-run verbatim):
  1. Bulk-loads sample_data/devices.csv and telemetry_readings.csv via
     `COPY` into the `verify` schema (schema_verification.sql already applied).
  2. Re-inserts the exact same rows to prove the unique constraint
     (device_id, recorded_at, idempotency_key) rejects duplicates.
  3. Runs the same aggregation shapes the Django ORM code in
     apps/analytics/services.py expresses (avg/min/max/count, hourly
     bucketing, per-device comparison) directly as SQL, and prints results.
  4. Runs a date-range query matching apps/telemetry/views.py's filtering.

This does NOT exercise Django, DRF, Celery, or the application code itself
(those require Django, which is not installed here) -- it verifies that the
underlying relational schema and query shapes are sound against a real
PostgreSQL server. Every statement is written to a temp .sql file and run
with `psql -f`, rather than `-c`, to avoid shell-quoting fragility.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "sample_data"
SCHEMA = "verify"
TMP_CSV_DIR = Path("/tmp/telemetryhub_verify")


def run_sql(sql: str) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False, dir="/tmp") as f:
        f.write(sql)
        path = f.name
    import os

    os.chmod(path, 0o644)
    result = subprocess.run(
        ["su", "postgres", "-c", f"psql -q -v ON_ERROR_STOP=1 -At -f {path}"],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr, file=sys.stderr)
        raise SystemExit(f"psql failed for script:\n{sql}")
    return result.stdout.strip()


def copy_csv(table: str, csv_filename: str, columns: str):
    csv_path = TMP_CSV_DIR / csv_filename
    sql = f"\\copy {SCHEMA}.{table} ({columns}) FROM '{csv_path}' WITH (FORMAT csv, HEADER true)\n"
    return run_sql(sql)


def main():
    TMP_CSV_DIR.mkdir(exist_ok=True)
    for name in ("devices.csv", "telemetry_readings.csv"):
        shutil.copy(SAMPLE / name, TMP_CSV_DIR / name)
    import os

    for p in TMP_CSV_DIR.glob("*"):
        os.chmod(p, 0o644)
    os.chmod(TMP_CSV_DIR, 0o755)

    print("=== 1. Loading sample owner + devices ===")
    run_sql(
        f"INSERT INTO {SCHEMA}.accounts_user (username, password, role) "
        "VALUES ('seed_owner', 'x', 'user') ON CONFLICT (username) DO NOTHING;"
    )
    owner_id = run_sql(f"SELECT id FROM {SCHEMA}.accounts_user WHERE username='seed_owner';")

    # owner_id is NOT NULL in the real schema but isn't present in the
    # sample CSV (it's assigned after load), so relax it for the load.
    run_sql(f"ALTER TABLE {SCHEMA}.devices_device ALTER COLUMN owner_id DROP NOT NULL;")

    copy_csv(
        "devices_device",
        "devices.csv",
        "id, name, device_type, location, expected_report_interval_seconds",
    )
    run_sql(f"UPDATE {SCHEMA}.devices_device SET owner_id = {owner_id} WHERE owner_id IS NULL;")
    run_sql(f"ALTER TABLE {SCHEMA}.devices_device ALTER COLUMN owner_id SET NOT NULL;")
    run_sql(f"SELECT setval('{SCHEMA}.devices_device_id_seq', (SELECT max(id) FROM {SCHEMA}.devices_device));")

    device_count = run_sql(f"SELECT count(*) FROM {SCHEMA}.devices_device;")
    print(f"Devices loaded: {device_count}")

    print("\n=== 2. Loading telemetry readings (first pass) ===")
    copy_csv(
        "telemetry_telemetryreading",
        "telemetry_readings.csv",
        "id, device_id, metric_type, value, unit, recorded_at, idempotency_key",
    )
    first_count = run_sql(f"SELECT count(*) FROM {SCHEMA}.telemetry_telemetryreading;")
    print(f"Readings loaded (pass 1): {first_count}")

    print("\n=== 3. Re-inserting the SAME rows (new ids) to prove the UNIQUE constraint rejects true duplicates ===")
    run_sql(
        f"SELECT setval('{SCHEMA}.telemetry_telemetryreading_id_seq', "
        f"(SELECT max(id) FROM {SCHEMA}.telemetry_telemetryreading));"
    )
    dup_check = run_sql(
        f"INSERT INTO {SCHEMA}.telemetry_telemetryreading "
        "(device_id, metric_type, value, unit, recorded_at, idempotency_key) "
        f"SELECT device_id, metric_type, value, unit, recorded_at, idempotency_key "
        f"FROM {SCHEMA}.telemetry_telemetryreading "
        "ON CONFLICT (device_id, recorded_at, idempotency_key) DO NOTHING "
        "RETURNING id;"
    )
    dup_inserted = len([line for line in dup_check.splitlines() if line.strip()])
    print(f"Rows actually inserted on duplicate re-insert attempt: {dup_inserted} (expected 0)")
    assert dup_inserted == 0, "UNIQUE constraint did not reject duplicates as expected!"

    final_count = run_sql(f"SELECT count(*) FROM {SCHEMA}.telemetry_telemetryreading;")
    print(f"Readings after duplicate-insert attempt: {final_count} (expected unchanged: {first_count})")
    assert final_count == first_count

    print("\n=== 4. Aggregation: per-device avg/min/max/count (mirrors apps/analytics/services.device_summary) ===")
    agg = run_sql(
        "SELECT device_id, metric_type, count(*), round(avg(value)::numeric,2), min(value), max(value) "
        f"FROM {SCHEMA}.telemetry_telemetryreading GROUP BY device_id, metric_type ORDER BY device_id LIMIT 5;"
    )
    print(agg)

    print("\n=== 5. Hourly bucketing (mirrors apps/analytics/services.aggregate_by_bucket) ===")
    hourly = run_sql(
        "SELECT date_trunc('hour', recorded_at) AS bucket, device_id, count(*), round(avg(value)::numeric,2) "
        f"FROM {SCHEMA}.telemetry_telemetryreading WHERE device_id = 1 "
        "GROUP BY bucket, device_id ORDER BY bucket LIMIT 5;"
    )
    print(hourly)

    print("\n=== 6. Date-range query (mirrors apps/telemetry/views.TelemetryReadingListView) ===")
    date_range = run_sql(
        f"SELECT count(*) FROM {SCHEMA}.telemetry_telemetryreading "
        "WHERE device_id = 1 AND recorded_at >= '2026-01-01T00:00:00Z' AND recorded_at < '2026-01-02T00:00:00Z';"
    )
    print(f"Device 1 readings on 2026-01-01: {date_range}")

    print("\n=== 7. Cross-device comparison (mirrors apps/analytics/services.compare_devices) ===")
    # Devices 3 (gateway) and 4 (temperature-sensor) are the two devices
    # whose metric_type is 'temperature' given the seeded device-type cycle.
    compare = run_sql(
        "SELECT device_id, count(*), round(avg(value)::numeric,2) "
        f"FROM {SCHEMA}.telemetry_telemetryreading "
        "WHERE device_id IN (3,4) AND metric_type='temperature' GROUP BY device_id ORDER BY device_id;"
    )
    print(compare)

    print("\nAll schema/query verification steps passed against real PostgreSQL 16.")


if __name__ == "__main__":
    main()
