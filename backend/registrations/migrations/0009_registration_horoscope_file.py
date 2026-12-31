from django.db import migrations, models
import registrations.models
import registrations.storage


class Migration(migrations.Migration):
    dependencies = [
        ("registrations", "0008_alter_interest_id_alter_profileview_id_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="registration",
            name="horoscope_file",
            field=models.FileField(
                blank=True,
                null=True,
                storage=registrations.storage.PrivateHoroscopeStorage(),
                upload_to=registrations.models.horoscope_upload_to,
            ),
        ),
    ]
