import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("devices", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="TelemetryReading",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "metric_type",
                    models.CharField(
                        choices=[
                            ("temperature", "Temperature"),
                            ("humidity", "Humidity"),
                            ("pressure", "Pressure"),
                            ("custom", "Custom"),
                        ],
                        max_length=20,
                    ),
                ),
                ("custom_metric_name", models.CharField(blank=True, default="", max_length=60)),
                ("value", models.FloatField()),
                ("unit", models.CharField(blank=True, default="", max_length=20)),
                ("recorded_at", models.DateTimeField()),
                ("received_at", models.DateTimeField(auto_now_add=True)),
                ("idempotency_key", models.CharField(max_length=128)),
                ("raw_payload", models.JSONField(blank=True, default=dict)),
                (
                    "device",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="readings",
                        to="devices.device",
                    ),
                ),
            ],
            options={"ordering": ["-recorded_at"]},
        ),
        migrations.AddIndex(
            model_name="telemetryreading",
            index=models.Index(fields=["device", "recorded_at"], name="telem_device_time_idx"),
        ),
        migrations.AddIndex(
            model_name="telemetryreading",
            index=models.Index(fields=["metric_type", "recorded_at"], name="telem_metric_time_idx"),
        ),
        migrations.AddConstraint(
            model_name="telemetryreading",
            constraint=models.UniqueConstraint(
                fields=("device", "recorded_at", "idempotency_key"), name="uniq_device_time_idempotency"
            ),
        ),
        migrations.CreateModel(
            name="DeviceHourlySummary",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                (
                    "metric_type",
                    models.CharField(
                        choices=[
                            ("temperature", "Temperature"),
                            ("humidity", "Humidity"),
                            ("pressure", "Pressure"),
                            ("custom", "Custom"),
                        ],
                        max_length=20,
                    ),
                ),
                ("bucket_start", models.DateTimeField()),
                ("count", models.PositiveIntegerField()),
                ("avg_value", models.FloatField()),
                ("min_value", models.FloatField()),
                ("max_value", models.FloatField()),
                ("computed_at", models.DateTimeField(auto_now=True)),
                (
                    "device",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="hourly_summaries",
                        to="devices.device",
                    ),
                ),
            ],
            options={"ordering": ["-bucket_start"]},
        ),
        migrations.AddIndex(
            model_name="devicehourlysummary",
            index=models.Index(fields=["device", "bucket_start"], name="telem_hourly_device_bucket_idx"),
        ),
        migrations.AddConstraint(
            model_name="devicehourlysummary",
            constraint=models.UniqueConstraint(
                fields=("device", "metric_type", "bucket_start"), name="uniq_device_metric_bucket"
            ),
        ),
    ]
