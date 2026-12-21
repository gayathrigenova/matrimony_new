from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("registrations", "0025_alter_profilelifecycleevent_action"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AdminProfileEdit",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("profile_name", models.CharField(blank=True, max_length=255)),
                ("matrimony_id", models.CharField(blank=True, max_length=20)),
                ("changed_fields", models.JSONField(blank=True, default=list)),
                ("performed_at", models.DateTimeField(auto_now_add=True)),
                ("admin", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="profile_edits", to=settings.AUTH_USER_MODEL)),
                ("registration", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="admin_edit_history", to="registrations.registration")),
            ],
            options={"ordering": ["-performed_at", "-pk"]},
        ),
        migrations.AlterField(
            model_name="profilelifecycleevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("PROFILE_ARCHIVED", "Profile archived"),
                    ("PROFILE_RECOVERED", "Profile recovered"),
                    ("ACCOUNT_DEACTIVATED", "Account deactivated"),
                    ("ACCOUNT_DEACTIVATION_REQUESTED", "Account deactivation requested"),
                    ("ACCOUNT_REACTIVATED", "Account reactivated"),
                    ("PROFILE_EDITED", "Profile edited"),
                ],
                max_length=32,
            ),
        ),
    ]
