"""Clientes: where the admin sets up the affiliate plan and moves the points of one customer.

Eduardo, 2026-12-22: «En clientes voy a poder yo modificar y configurar el plan de afiliados». The
table that ranked the customers is gone; redeeming points is still done here.
"""

import re
import uuid
from decimal import Decimal

from django.db import models
from django.urls import reverse

from ventas.models import LoyaltyCustomer, LoyaltySettings, LoyaltyTier
from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import make_order


def make_plan(*, active=True):
    plan = LoyaltySettings(
        pk=True,
        point_value_mxn=Decimal("1.00"),
        min_order_mxn=Decimal("150.00"),
        is_active=active,
    )
    models.Model.save(plan, force_insert=True)
    for number, (name, spend, percent) in enumerate(
        (("Nivel 1", "0", "1"), ("Nivel 2", "5000", "2.5")), start=1
    ):
        tier = LoyaltyTier(
            pk=number, name=name, min_spend_mxn=Decimal(spend), earn_pct=Decimal(percent)
        )
        models.Model.save(tier, force_insert=True)


class AffiliatePlanTests(SalesTestCase):
    def page(self):
        response = self.client.get(reverse("panel:clientes"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def form(self, html, action, value):
        """The form that posts to `action` and holds `value`."""
        for form in re.findall(r"<form .*?</form>", html, re.S):
            if f'action="{reverse(action)}"' in form and value in form:
                return form
        self.fail(f"no form for {action} with {value}")

    def test_the_rules_of_the_plan_are_a_form_with_what_is_saved(self):
        make_plan()
        form = self.form(self.page(), "panel:lealtad_ajustes", "point_value_mxn")

        self.assertIn(
            'name="point_value_mxn" type="text" inputmode="decimal" required value="1.00"', form
        )
        self.assertIn(
            'name="min_order_mxn" type="text" inputmode="decimal" required value="150.00"', form
        )
        self.assertRegex(form, r'name="is_active"[^>]* checked')
        self.assertIn("csrfmiddlewaretoken", form)

    def test_each_level_can_be_changed_or_deleted_and_says_what_it_gives_back(self):
        make_plan()
        html = self.page()
        level = self.form(html, "panel:lealtad_nivel", 'value="Nivel 2"')

        self.assertIn('name="id" value="2"', level)
        self.assertIn('value="5000.00"', level)
        self.assertIn('value="2.50"', level)
        self.assertIn(
            'name="id" value="2"', self.form(html, "panel:lealtad_nivel_borrar", 'value="2"')
        )
        text = " ".join(re.sub(r"<[^>]+>", " ", html).split())
        self.assertIn("$10 de regreso por cada $1,000", text)
        self.assertIn("$25 de regreso por cada $1,000", text)

    def test_a_new_level_has_its_own_empty_form(self):
        make_plan()

        self.assertIn(
            "Agregar nivel", self.form(self.page(), "panel:lealtad_nivel", 'name="id" value=""')
        )

    def test_it_says_whether_the_plan_is_on(self):
        make_plan(active=False)
        html = self.page()

        self.assertIn(">Apagado</p>", html)
        self.assertNotRegex(html, r'name="is_active"[^>]* checked')

    def test_no_customer_is_on_the_page(self):
        make_plan()
        make_order("delivered", name="Lucía Test")

        self.assertNotIn("Lucía Test", self.page())

    def test_the_points_of_a_customer_can_be_added_or_redeemed(self):
        make_plan()
        for number, name, points in ((1, "Beto", 0), (2, "Ana", 1250)):
            account = LoyaltyCustomer(user_id=uuid.UUID(int=number), full_name=name, points=points)
            models.Model.save(account, force_insert=True)
        form = self.form(self.page(), "panel:lealtad_puntos", 'name="points"')

        self.assertEqual(
            re.findall(r'<option value="([^"]+)">([^<]+)</option>', form),
            [
                (str(uuid.UUID(int=2)), "Ana (1,250 puntos)"),
                (str(uuid.UUID(int=1)), "Beto (0 puntos)"),
                ("sumar", "Sumar"),
                ("canje", "Canjear"),
            ],
        )
        self.assertRegex(form, r'name="note"[^>]* required')
        self.assertIn("csrfmiddlewaretoken", form)

    def test_with_no_accounts_there_are_no_points_to_move(self):
        make_plan()

        self.assertNotIn(reverse("panel:lealtad_puntos"), self.page())

    def test_without_the_plan_in_the_database_it_says_so(self):
        html = self.page()

        self.assertIn("El plan todavía no está disponible", html)
        self.assertNotIn('<form method="post" action="/panel/lealtad', html)
