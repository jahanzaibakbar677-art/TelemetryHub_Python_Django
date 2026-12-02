"""Converts telemetry_telemetryreading into a TimescaleDB hypertable.

This requires the `timescaledb` extension to be installed in the target
PostgreSQL database (the project's docker-compose.yml uses the
`timescale/timescaledb:latest-pg16` image for exactly this reason).

NOT VERIFIED IN THIS SANDBOX: the sandbox PostgreSQL 16 install has no
`timescaledb` extension available (`SELECT * FROM pg_available_extensions
WHERE name LIKE '%timescale%'` returns zero rows) and there is no network
access to install it, so this migration's `CREATE EXTENSION` and
`create_hypertable()` calls have never actually been executed against a
real TimescaleDB instance. See PROJECT_REPORT.md.

create_hypertable() requires any unique index on the target table to
include the partitioning column, which is why
TelemetryReading.Meta.constraints uses ("device", "recorded_at",
"idempotency_key") rather than a two-column key -- this migration would
fail at the `create_hypertable` call otherwise.
"""
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("telemetry", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE EXTENSION IF NOT EXISTS timescaledb;",
            reverse_sql=migrations.RunSQL.noop,
        ),
        migrations.RunSQL(
            sql=(
                "SELECT create_hypertable("
                "'telemetry_telemetryreading', 'recorded_at', "
                "if_not_exists => TRUE, migrate_data => TRUE);"
            ),
            reverse_sql=migrations.RunSQL.noop,
        ),
        # 90-day retention policy: drop chunks older than 90 days. Adjust or
        # remove depending on compliance/retention requirements.
        migrations.RunSQL(
            sql="SELECT add_retention_policy('telemetry_telemetryreading', INTERVAL '90 days', if_not_exists => TRUE);",
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
