from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("panel", "0003_agendanote")]

    operations = [
        migrations.AddField(
            model_name="agendanote",
            name="kind",
            field=models.CharField(
                choices=[
                    ("pedido", "Pedido"),
                    ("personal", "Personal"),
                    ("anuncio", "Anuncio"),
                    ("nota", "Nota"),
                ],
                default="nota",
                max_length=10,
                verbose_name="tipo",
            ),
        ),
        migrations.AddField(
            model_name="agendanote",
            name="time",
            field=models.TimeField(blank=True, null=True, verbose_name="hora"),
        ),
        migrations.AlterModelOptions(
            name="agendanote",
            options={
                "ordering": ["date", "time", "id"],
                "verbose_name": "nota de agenda",
                "verbose_name_plural": "notas de agenda",
            },
        ),
    ]
