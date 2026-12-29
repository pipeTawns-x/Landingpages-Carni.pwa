"""One model for everybody: a visitor cannot keep it, and who arrives waits a little."""

import threading
from unittest import mock

from django.core.cache import cache

from asistente import modelo
from asistente.tests.support import AssistantTestCase


class TurnTests(AssistantTestCase):
    def post(self):
        sent = {"mensaje": "quiero un ribeye"}
        return self.client.post(self.address, sent, content_type="application/json").json()

    def modes(self, user, times):
        cache.clear()
        self.sign_in(user)
        return [self.post()["modo"] for _ in range(times)]

    def test_a_visitor_gets_fewer_answers_of_the_model_than_an_account(self):
        self.assertEqual(self.modes(None, 5), ["modelo"] * 3 + ["reglas"] * 2)
        self.assertEqual(self.modes(self.ana, 5), ["modelo"] * 5)
        self.assertEqual(self.modes(self.ana, 9)[-1], "reglas")

    def test_past_the_limit_the_store_still_answers_and_says_why(self):
        self.modes(None, 3)

        answer = self.post()

        self.assertIn("$350.00 / kg", answer["respuesta"])
        self.assertIn("IA", answer["aviso"])

    def hold_the_turn(self):
        cache.clear()
        held = modelo.turn()
        held.__enter__()
        # Kept until the test ends: a turn nobody holds on to gives itself back.
        self.addCleanup(held.__exit__, None, None, None)
        return held

    def test_who_arrives_while_it_is_busy_waits_for_its_turn(self):
        held = self.hold_the_turn()
        release = threading.Timer(0.3, held.__exit__, (None, None, None))
        release.start()
        self.addCleanup(release.join)

        self.assertEqual(self.post()["modo"], "modelo")

    def test_the_wait_is_short_and_then_the_store_answers(self):
        self.hold_the_turn()

        with mock.patch.object(modelo, "WAIT_SECONDS", 0.3):
            answer = self.post()

        self.assertIn("ocupado", answer["aviso"])
        self.assertEqual(self.model.received, [])

    def test_only_a_few_wait_at_once(self):
        self.hold_the_turn()

        with mock.patch.object(modelo, "WAITING_MOST", 0), mock.patch("time.sleep") as slept:
            answer = self.post()

        self.assertIn("ocupado", answer["aviso"])
        slept.assert_not_called()
