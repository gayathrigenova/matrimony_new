from django.db import migrations, models


def seed_matrimony_id_sequence(apps, schema_editor):
    Registration = apps.get_model("registrations", "Registration")
    Sequence = apps.get_model("registrations", "MatrimonyIdSequence")
    db_alias = schema_editor.connection.alias
    highest_number = 0
    for matrimony_id in Registration.objects.using(db_alias).filter(
        matrimony_id__startswith="KM1258"
    ).values_list("matrimony_id", flat=True):
        suffix = matrimony_id[len("KM1258"):]
        if suffix.isdigit():
            highest_number = max(highest_number, int(suffix))
    Sequence.objects.using(db_alias).create(
        pk=1,
        last_number=highest_number,
    )


class Migration(migrations.Migration):

    dependencies = [
        ("registrations", "0018_registration_held_at_registration_held_by_and_more"),
    ]

    operations = [
        migrations.CreateModel(
            name="MatrimonyIdSequence",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "last_number",
                    models.PositiveBigIntegerField(default=0),
                ),
            ],
        ),
        migrations.RunPython(
            seed_matrimony_id_sequence,
            migrations.RunPython.noop,
        ),
    ]
