"""The metrics the home of the panel hands to its template (ventas/views/tablero.py)."""

from django.urls import reverse

from ventas.tests.support import SalesTestCase
from ventas.tests.test_dashboard import KPIS


class LeastSoldTests(SalesTestCase):
    def test_the_least_sold_products_reach_the_home(self):
        least = [{"producto": "Chuleta ahumada", "ingreso": "40.00", "kg": "0.400"}]
        self.gateway.kpis = {**KPIS, "bottom5": least}

        response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.context["metrics"]["bottom5"], least)

    def test_without_least_sold_data_the_list_is_empty(self):
        self.gateway.kpis = KPIS

        response = self.client.get(reverse("panel:inicio"))

        self.assertEqual(response.context["metrics"]["bottom5"], [])


class NoVClassesTests(SalesTestCase):
    """GGA: the bars use the panel step partials, never generated `v-` classes."""

    def test_the_rendered_home_has_no_v_class_and_the_context_gives_plain_steps(self):
        import re

        self.gateway.kpis = KPIS

        response = self.client.get(reverse("panel:inicio"))

        html = response.content.decode()
        classes = " ".join(re.findall(r'class="([^"]*)"', html)).split()
        self.assertEqual([name for name in classes if name.startswith("v-")], [])
        metrics = response.context["metrics"]
        self.assertTrue(all(isinstance(day["bar_step"], int) for day in metrics["semana"]))
        self.assertTrue(all(isinstance(row["width_step"], int) for row in metrics["top5"]))
        self.assertNotIn("bar_class", metrics["semana"][0])
