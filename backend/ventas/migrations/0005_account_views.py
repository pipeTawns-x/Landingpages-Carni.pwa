from django.db import migrations, models


class Migration(migrations.Migration):
    """State only: both are views of Supabase (supabase/migrations), Django never creates them."""

    dependencies = [
        ("ventas", "0004_charge_key_and_point_states"),
    ]

    operations = [
        migrations.CreateModel(
            name="AccountPhone",
            fields=[
                ("account_id", models.UUIDField(primary_key=True, serialize=False)),
                ("phone_masked", models.TextField(blank=True, null=True)),
            ],
            options={
                "db_table": "panel_account_phones",
                "managed": False,
            },
        ),
        migrations.CreateModel(
            name="OrderAccount",
            fields=[
                ("order_id", models.UUIDField(primary_key=True, serialize=False)),
                ("account_id", models.UUIDField()),
            ],
            options={
                "db_table": "panel_order_accounts",
                "managed": False,
            },
        ),
    ]
