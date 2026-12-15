from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("registrations", "0023_remove_interest_unique_interest_interest_is_read_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="registration",
            name="hold_previous_status",
            field=models.CharField(blank=True, default="", max_length=30),
        ),
    ]
