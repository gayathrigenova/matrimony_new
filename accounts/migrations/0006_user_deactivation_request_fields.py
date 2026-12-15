from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0005_user_email_normalized_unique"),
    ]

    operations = [
        migrations.AddField(
            model_name="user",
            name="deactivation_requested",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="user",
            name="deactivation_requested_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="user",
            name="deactivation_reason",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
    ]
