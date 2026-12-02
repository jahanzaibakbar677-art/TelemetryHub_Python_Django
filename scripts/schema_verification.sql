-- Hand-translated equivalent of what `manage.py migrate` would create from
-- the Django migrations in apps/*/migrations/. Used ONLY to verify the data
-- model (constraints, indexes, aggregation queries) against a real
-- PostgreSQL 16 server in this sandbox, since Django itself is not
-- installed here (see PROJECT_REPORT.md). Not used in production -- the
-- real schema is owned by Django's migrations.

DROP SCHEMA IF EXISTS verify CASCADE;
CREATE SCHEMA verify;
SET search_path TO verify;

CREATE TABLE accounts_user (
    id BIGSERIAL PRIMARY KEY,
    username VARCHAR(150) UNIQUE NOT NULL,
    email VARCHAR(254) NOT NULL DEFAULT '',
    password VARCHAR(128) NOT NULL,
    role VARCHAR(16) NOT NULL DEFAULT 'user',
    is_staff BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE devices_project (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    owner_id BIGINT NOT NULL REFERENCES accounts_user(id) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (name, owner_id)
);

CREATE TABLE devices_device (
    id BIGSERIAL PRIMARY KEY,
    name VARCHAR(120) NOT NULL,
    device_type VARCHAR(60) NOT NULL,
    location VARCHAR(200) NOT NULL DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    owner_id BIGINT NOT NULL REFERENCES accounts_user(id) ON DELETE CASCADE,
    project_id BIGINT NULL REFERENCES devices_project(id) ON DELETE SET NULL,
    status VARCHAR(16) NOT NULL DEFAULT 'active',
    expected_report_interval_seconds INTEGER NOT NULL DEFAULT 300,
    last_seen_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    deactivated_at TIMESTAMPTZ NULL
);
CREATE INDEX devices_dev_owner_status_idx ON devices_device (owner_id, status);
CREATE INDEX devices_dev_last_seen_idx ON devices_device (last_seen_at);

CREATE TABLE devices_deviceapikey (
    id BIGSERIAL PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices_device(id) ON DELETE CASCADE,
    key_prefix VARCHAR(12) NOT NULL,
    hashed_key VARCHAR(64) UNIQUE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    revoked_at TIMESTAMPTZ NULL
);
CREATE INDEX devices_dev_key_prefix_idx ON devices_deviceapikey (key_prefix);

CREATE TABLE telemetry_telemetryreading (
    id BIGSERIAL PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices_device(id) ON DELETE CASCADE,
    metric_type VARCHAR(20) NOT NULL,
    custom_metric_name VARCHAR(60) NOT NULL DEFAULT '',
    value DOUBLE PRECISION NOT NULL,
    unit VARCHAR(20) NOT NULL DEFAULT '',
    recorded_at TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    idempotency_key VARCHAR(128) NOT NULL,
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT uniq_device_time_idempotency UNIQUE (device_id, recorded_at, idempotency_key)
);
CREATE INDEX telem_device_time_idx ON telemetry_telemetryreading (device_id, recorded_at);
CREATE INDEX telem_metric_time_idx ON telemetry_telemetryreading (metric_type, recorded_at);

CREATE TABLE telemetry_devicehourlysummary (
    id BIGSERIAL PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices_device(id) ON DELETE CASCADE,
    metric_type VARCHAR(20) NOT NULL,
    bucket_start TIMESTAMPTZ NOT NULL,
    count INTEGER NOT NULL,
    avg_value DOUBLE PRECISION NOT NULL,
    min_value DOUBLE PRECISION NOT NULL,
    max_value DOUBLE PRECISION NOT NULL,
    computed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uniq_device_metric_bucket UNIQUE (device_id, metric_type, bucket_start)
);

CREATE TABLE analytics_alertrule (
    id BIGSERIAL PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices_device(id) ON DELETE CASCADE,
    metric_type VARCHAR(20) NOT NULL,
    operator VARCHAR(4) NOT NULL,
    threshold DOUBLE PRECISION NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE analytics_alert (
    id BIGSERIAL PRIMARY KEY,
    rule_id BIGINT NOT NULL REFERENCES analytics_alertrule(id) ON DELETE CASCADE,
    reading_value DOUBLE PRECISION NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    triggered_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    acknowledged_at TIMESTAMPTZ NULL
);

CREATE TABLE health_devicehealthevent (
    id BIGSERIAL PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices_device(id) ON DELETE CASCADE,
    previous_state VARCHAR(16) NOT NULL,
    new_state VARCHAR(16) NOT NULL,
    detected_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    detail VARCHAR(255) NOT NULL DEFAULT ''
);
