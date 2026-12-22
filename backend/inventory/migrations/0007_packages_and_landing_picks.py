# Three tables that Supabase owns (supabase/migrations/20261222000001): managed=False, so this
# migration changes nothing in production. The test runner builds them in SQLite.
import django.core.validators
import django.db.models.deletion
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('inventory', '0006_product_source_and_piece_tolerance'),
    ]

    operations = [
        migrations.CreateModel(
            name='LandingPick',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('section', models.TextField(choices=[('carousel', 'Carrusel'), ('new', 'Lo nuevo'), ('popular', 'Lo que se lleva la gente')])),
                ('position', models.PositiveSmallIntegerField(default=0)),
            ],
            options={
                'verbose_name': 'producto de la portada',
                'verbose_name_plural': 'productos de la portada',
                'db_table': 'landing_picks',
                'ordering': ['section', 'position', 'pk'],
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='Package',
            fields=[
                ('product', models.OneToOneField(db_column='product_id', on_delete=django.db.models.deletion.CASCADE, primary_key=True, related_name='package', serialize=False, to='inventory.product')),
                ('serves', models.PositiveSmallIntegerField(blank=True, null=True, validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(500)], verbose_name='personas')),
            ],
            options={
                'verbose_name': 'paquete',
                'verbose_name_plural': 'paquetes',
                'db_table': 'packages',
                'managed': False,
            },
        ),
        migrations.CreateModel(
            name='PackageItem',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.TextField(blank=True, default='', verbose_name='nombre')),
                ('amount', models.DecimalField(decimal_places=3, max_digits=10, validators=[django.core.validators.MinValueValidator(Decimal('0.001'))], verbose_name='cantidad')),
                ('unit', models.TextField(choices=[('kg', 'kg'), ('piece', 'pieza'), ('package', 'paquete')], default='kg', verbose_name='unidad')),
                ('detail', models.TextField(blank=True, default='', verbose_name='detalle')),
                ('is_extra', models.BooleanField(default=False, verbose_name='complemento')),
                ('position', models.PositiveSmallIntegerField(default=0, verbose_name='orden')),
            ],
            options={
                'verbose_name': 'contenido del paquete',
                'verbose_name_plural': 'contenido del paquete',
                'db_table': 'package_items',
                'ordering': ['position', 'pk'],
                'managed': False,
            },
        ),
    ]
