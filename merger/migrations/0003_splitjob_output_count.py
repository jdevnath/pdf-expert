from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("merger", "0002_splitjob"),
    ]

    operations = [
        migrations.AddField(
            model_name="splitjob",
            name="output_count",
            field=models.PositiveIntegerField(default=0),
        ),
    ]
