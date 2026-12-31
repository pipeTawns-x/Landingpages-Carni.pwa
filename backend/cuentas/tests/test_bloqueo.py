"""An account the owner does not let in stays out by every door, and can be let in again."""

import uuid

from django.test import TestCase

from api.tests.test_cuenta import ACCOUNT_URL, browser, make_account, open_session, with_key
from cuentas import bloqueo, equipo
from cuentas.models import CuentaBloqueada
from panel.models import Profile
from panel.tests import insert_profile

ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
SUSPENDED = {"detail": "Esta cuenta está suspendida. Escríbenos por WhatsApp."}


class BlockedAccountTests(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")

    def test_neither_her_key_nor_an_open_session_work_any_more(self):
        client = browser()
        open_session(client, ANA)
        self.assertEqual(client.get(ACCOUNT_URL).status_code, 200)

        bloqueo.bloquear(ANA, "Mensajes de riesgo", "duena")

        self.assertEqual(client.get(ACCOUNT_URL).status_code, 401)
        refused = with_key(ANA).get(ACCOUNT_URL)
        self.assertEqual((refused.status_code, refused.json()), (403, SUSPENDED))
        again = open_session(browser(), ANA)
        self.assertEqual((again.status_code, again.json()), (403, SUSPENDED))

    def test_an_account_that_never_came_in_is_kept_out_too(self):
        bloqueo.bloquear(ANA, "Mensajes de riesgo", "duena")

        self.assertEqual(open_session(browser(), ANA).status_code, 403)

    def test_lifting_it_lets_her_in_and_keeps_what_happened(self):
        open_session(browser(), ANA)
        bloqueo.bloquear(ANA, "Mensajes de riesgo", "duena")

        self.assertTrue(bloqueo.levantar(ANA))
        self.assertFalse(bloqueo.levantar(ANA))

        self.assertEqual(open_session(browser(), ANA).status_code, 204)
        row = CuentaBloqueada.objects.get()
        self.assertEqual((row.reason, row.blocked_by), ("Mensajes de riesgo", "duena"))
        self.assertIsNotNone(row.lifted_at)

    def test_who_runs_the_store_or_works_in_it_is_not_blocked_by_mistake(self):
        admin = uuid.uuid4()
        insert_profile(admin, Profile.ADMIN)
        equipo.agregar(ANA, "Ana")

        for account in (admin, ANA):
            with self.assertRaises(bloqueo.NoSePuede):
                bloqueo.bloquear(account, "x", "duena")
        self.assertFalse(CuentaBloqueada.objects.exists())
