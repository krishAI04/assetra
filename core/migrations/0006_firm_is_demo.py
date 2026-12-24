from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_aidocumentanalysis"),
    ]

    operations = [
        migrations.AddField(
            model_name="firm",
            name="is_demo",
            field=models.BooleanField(default=False, editable=False),
        ),
    ]
