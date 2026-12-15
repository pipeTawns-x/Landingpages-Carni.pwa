"""The schema contract of the five ticket apps: their tables and migrations."""

import io

from django.apps import apps
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

APPS = ("address", "billing_profile", "product", "cart", "order_manager")
# The tables Django owns: its own, and those of its auth app. Everything else a foreign key of
# these apps reaches belongs to Supabase (`public.products`, ...) and must not get a constraint.
DJANGO_OWNED = {"auth", *APPS}


def foreign_keys():
    """Every foreign key and one-to-one of the five apps, as (label, field, owned-by-Django)."""
    found = []
    for label in APPS:
        for model in apps.get_app_config(label).get_models():
            if model._meta.proxy:  # a proxy has no fields of its own: those are inventory's
                continue
            for field in model._meta.concrete_fields:
                if field.many_to_one or field.one_to_one:
                    target = field.related_model._meta.concrete_model
                    found.append((str(field), field, target._meta.app_label in DJANGO_OWNED))
    return found


class ForeignKeyConstraintTests(SimpleTestCase):
    def test_a_foreign_key_to_a_supabase_table_has_no_database_constraint(self):
        keys = foreign_keys()

        # The test must not pass by looking at nothing: the line of a ticket does point at Supabase.
        self.assertIn("cart.CartItem.product", [name for name, _, owned in keys if not owned])
        for name, field, owned in keys:
            with self.subTest(field=name):
                self.assertEqual(field.db_constraint, owned)


class MigrationsTests(TestCase):
    def test_the_models_of_the_five_apps_match_their_migrations(self):
        out = io.StringIO()

        try:
            call_command("makemigrations", *APPS, check=True, dry_run=True, stdout=out)
        except SystemExit:
            self.fail(f"The models differ from their migrations:\n{out.getvalue()}")

        self.assertIn("No changes detected", out.getvalue())
