from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("merger", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="SplitJob",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("source_file", models.FileField(upload_to="uploads/")),
                ("result_file", models.FileField(blank=True, null=True, upload_to="split/")),
                ("page_count", models.PositiveIntegerField(default=0)),
            ],
        ),
    ]
