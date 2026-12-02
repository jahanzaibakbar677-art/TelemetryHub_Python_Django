import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("devices", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="AlertRule",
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
                (
                    "operator",
                    models.CharField(
                        choices=[("gt", ">"), ("lt", "<"), ("gte", ">="), ("lte", "<=")], max_length=4
                    ),
                ),
                ("threshold", models.FloatField()),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "device",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="alert_rules",
                        to="devices.device",
                    ),
                ),
            ],
        ),
        migrations.AddIndex(
            model_name="alertrule",
            index=models.Index(fields=["device", "metric_type", "is_active"], name="analytics_rule_dev_metric_idx"),
        ),
        migrations.CreateModel(
            name="Alert",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("reading_value", models.FloatField()),
                ("recorded_at", models.DateTimeField()),
                ("triggered_at", models.DateTimeField(auto_now_add=True)),
                ("acknowledged_at", models.DateTimeField(blank=True, null=True)),
                (
                    "rule",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="alerts",
                        to="analytics.alertrule",
                    ),
                ),
            ],
            options={"ordering": ["-triggered_at"]},
        ),
        migrations.AddIndex(
            model_name="alert",
            index=models.Index(fields=["rule", "triggered_at"], name="analytics_alert_rule_trig_idx"),
        ),
    ]
