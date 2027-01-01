from django.db import migrations, models
import registrations.storage


class Migration(migrations.Migration):

    dependencies = [
        ("adminpanel", "0002_profilechange"),
    ]

    operations = [
        migrations.AddField(
            model_name="profilechange",
            name="pending_profile_photo",
            field=models.ImageField(blank=True, null=True, storage=registrations.storage.PrivateHoroscopeStorage(), upload_to="profiles/pending_edits/"),
        ),
    ]
