from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("connections", "0002_connection_environment_connection_is_production_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="connection",
            name="connection_status",
            field=models.CharField(
                choices=[
                    ("unknown", "Not checked"),
                    ("connected", "Connected"),
                    ("disconnected", "Disconnected"),
                ],
                default="unknown",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="connection",
            name="last_tested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="connection",
            name="last_failure_category",
            field=models.CharField(
                blank=True,
                choices=[
                    ("credentials", "Credentials"),
                    ("network", "Network / host"),
                    ("ssl", "SSL / TLS"),
                    ("ssh", "SSH tunnel"),
                    ("other", "Other"),
                ],
                default="",
                max_length=16,
            ),
        ),
    ]
