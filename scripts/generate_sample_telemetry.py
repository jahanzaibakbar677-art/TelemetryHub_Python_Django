#!/usr/bin/env python3
"""Generates a reproducible sample telemetry dataset (users, devices,
readings) and writes it to sample_data/.

This is standalone (pure stdlib, no Django import) so it can run in this
sandbox without Django installed, and is also what PROJECT_REPORT.md points
to as the "reproducible sample telemetry dataset" required by the project
spec. The generated CSV is also used by scripts/verify_schema_with_postgres.py
to load real rows into the real PostgreSQL instance for verification.
"""
import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path

SEED = 42
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "sample_data"

DEVICE_TYPES = ["temperature-sensor", "humidity-sensor", "pressure-sensor", "gateway"]
METRICS = {
    "temperature-sensor": ("temperature", "C", 15.0, 30.0),
    "humidity-sensor": ("humidity", "%", 30.0, 70.0),
    "pressure-sensor": ("pressure", "hPa", 980.0, 1030.0),
    "gateway": ("temperature", "C", 15.0, 30.0),
}


def generate(num_devices: int = 10, hours: int = 48, readings_per_hour: int = 4, seed: int = SEED):
    rng = random.Random(seed)
    OUTPUT_DIR.mkdir(exist_ok=True)

    devices = []
    for i in range(1, num_devices + 1):
        device_type = DEVICE_TYPES[i % len(DEVICE_TYPES)]
        devices.append(
            {
                "id": i,
                "name": f"device-{i:03d}",
                "device_type": device_type,
                "location": f"zone-{(i % 4) + 1}",
                "expected_report_interval_seconds": 3600 // readings_per_hour,
            }
        )

    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    readings = []
    reading_id = 1
    for device in devices:
        metric_type, unit, lo, hi = METRICS[device["device_type"]]
        base = rng.uniform(lo, hi)
        for hour in range(hours):
            for sample in range(readings_per_hour):
                ts = start + timedelta(hours=hour, minutes=sample * (60 // readings_per_hour))
                # Inject a small amount of drift + noise, and occasionally an
                # out-of-range spike so threshold-alert logic has something
                # real to detect.
                drift = 0.01 * hour
                noise = rng.uniform(-1.5, 1.5)
                spike = (hi - lo) * 0.8 if rng.random() < 0.01 else 0
                value = round(base + drift + noise + spike, 2)
                readings.append(
                    {
                        "id": reading_id,
                        "device_id": device["id"],
                        "metric_type": metric_type,
                        "value": value,
                        "unit": unit,
                        "recorded_at": ts.isoformat(),
                        "idempotency_key": f"dev{device['id']}-{ts.strftime('%Y%m%dT%H%M%S')}",
                    }
                )
                reading_id += 1

    with open(OUTPUT_DIR / "devices.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(devices[0].keys()))
        writer.writeheader()
        writer.writerows(devices)

    with open(OUTPUT_DIR / "telemetry_readings.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(readings[0].keys()))
        writer.writeheader()
        writer.writerows(readings)

    with open(OUTPUT_DIR / "manifest.json", "w") as f:
        json.dump(
            {
                "seed": seed,
                "num_devices": num_devices,
                "hours": hours,
                "readings_per_hour": readings_per_hour,
                "total_readings": len(readings),
            },
            f,
            indent=2,
        )

    print(f"Generated {len(devices)} devices and {len(readings)} readings into {OUTPUT_DIR}")
    return devices, readings


if __name__ == "__main__":
    generate()
