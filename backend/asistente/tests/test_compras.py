"""The chat reads the real purchases of the account that is signed in, and of no other."""

import uuid

from api.tests.test_cuenta import counter_purchase, make_order, online_purchase

from .support import AssistantTestCase


class RealPurchaseTests(AssistantTestCase):
    QUESTION = "¿Qué compré la última vez?"

    def setUp(self):
        super().setUp()
        self.ana_account = uuid.UUID(self.ana.username)
        counter_purchase(self.ana_account, days_ago=2, total="90.00", product="Chorizo")
        make_order(product="Guest order")

    def test_ana_hears_her_last_purchase_and_beto_never_hears_it(self):
        of_ana = self.said(self.QUESTION, self.ana)["respuesta"]
        of_beto = self.said(self.QUESTION, self.beto)["respuesta"]

        self.assertIn("1.5 kg Chorizo", of_ana)
        self.assertIn("$90.00", of_ana)
        self.assertNotIn("Chorizo", of_beto)

    def test_a_cancelled_order_is_not_a_purchase(self):
        online_purchase(self.ana_account, status="cancelled", product="Ribeye")

        answer = self.said(self.QUESTION, self.ana)["respuesta"]

        self.assertIn("1.5 kg Chorizo", answer)
        self.assertNotIn("Ribeye", answer)
