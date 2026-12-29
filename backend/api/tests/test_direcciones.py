"""`/api/v1/cuenta/direcciones/` and `/cuenta/facturacion/`: the addresses of whoever asks."""

import uuid
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from address.models import Address
from api.tests.test_cuenta import browser, make_account, open_session, with_key
from billing_profile.models import BillingProfile

URL = "/api/v1/cuenta/direcciones/"
BILLING = "/api/v1/cuenta/facturacion/"
ANA = uuid.UUID("00000000-0000-4000-8000-00000000a001")
CARLA = uuid.UUID("00000000-0000-4000-8000-00000000a002")
HOME = {
    "calle": "Damián Carmona 100",
    "ciudad": "San Luis Potosí",
    "estado": "SLP",
    "codigo_postal": "78000",
}


def address(owner, street="Carranza 200"):
    return Address.objects.create(
        account_id=owner,
        street=street,
        city="SLP",
        state="SLP",
        country="México",
        postal_code="78000",
    )


class AccountsCase(TestCase):
    def setUp(self):
        make_account(ANA, "Ana Ruiz")
        make_account(CARLA, "Carla Gómez", masked="********22")
        self.ana = with_key(ANA)

    def one(self, row):
        return f"{URL}{row.pk}/"


class AddressTests(AccountsCase):
    def test_a_new_one_is_201_and_answers_the_shape_of_the_list(self):
        response = self.ana.post(URL, HOME, format="json")

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        row = Address.objects.get()
        expected = {"id": row.pk, **HOME, "pais": "México", "en_facturas": False}
        self.assertEqual(response.json(), expected)
        self.assertEqual(row.account_id, ANA)
        self.assertEqual(self.ana.get(URL).json(), {"direcciones": [expected]})

    def test_the_list_has_only_what_is_mine(self):
        mine = address(ANA)
        address(CARLA)
        address(None)  # written by staff before addresses had an owner

        response = self.ana.get(URL)

        self.assertEqual([row["id"] for row in response.json()["direcciones"]], [mine.pk])
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def test_what_is_missing_is_said_field_by_field(self):
        response = self.ana.post(URL, {}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.json()), {"calle", "ciudad", "estado", "codigo_postal"})
        self.assertFalse(Address.objects.exists())

    def test_a_mexican_postal_code_is_five_digits(self):
        for bad in ("7800", "780000", "7800A", "７８０００"):
            for country in ({}, {"pais": "mexico"}, {"pais": "MÉXICO"}):
                response = self.ana.post(URL, {**HOME, **country, "codigo_postal": bad})
                self.assertEqual(response.status_code, 400, (bad, country))
                self.assertIn("codigo_postal", response.json())
        abroad = {**HOME, "pais": "Canadá", "codigo_postal": "K1A 0B1"}

        self.assertEqual(self.ana.post(URL, abroad, format="json").status_code, 201)

    def test_a_field_takes_no_more_than_its_column(self):
        response = self.ana.post(URL, {**HOME, "calle": "x" * 101}, format="json")

        self.assertEqual((response.status_code, list(response.json())), (400, ["calle"]))

    def test_put_replaces_and_patch_changes_one_thing(self):
        row = address(ANA)

        put = self.ana.put(self.one(row), HOME, format="json")
        patch = self.ana.patch(self.one(row), {"calle": "Universidad 5"}, format="json")

        self.assertEqual((put.status_code, patch.status_code), (200, 200))
        self.assertEqual(put.json()["calle"], "Damián Carmona 100")
        self.assertEqual(
            patch.json(),
            {
                "id": row.pk,
                **HOME,
                "calle": "Universidad 5",
                "pais": "México",
                "en_facturas": False,
            },
        )
        self.assertEqual(self.ana.put(self.one(row), {"calle": "Sola"}).status_code, 400)

    def test_patch_checks_the_postal_code_against_the_country_it_has(self):
        row = address(ANA)

        response = self.ana.patch(self.one(row), {"codigo_postal": "12"}, format="json")

        self.assertEqual(response.status_code, 400)
        row.refresh_from_db()
        self.assertEqual(row.postal_code, "78000")

    def test_delete_is_204(self):
        row = address(ANA)

        response = self.ana.delete(self.one(row))

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Address.objects.exists())

    def test_what_is_not_mine_is_404_and_stays_as_it_was(self):
        for row in (address(CARLA, "De Carla"), address(None, "Sin dueño")):
            for ask in (self.ana.get, self.ana.delete):
                self.assertEqual(ask(self.one(row)).status_code, 404, row.street)
            for write in (self.ana.put, self.ana.patch):
                self.assertEqual(write(self.one(row), HOME).status_code, 404, row.street)
        self.assertEqual(
            sorted(Address.objects.values_list("street", flat=True)), ["De Carla", "Sin dueño"]
        )

    def test_five_is_the_most_and_each_account_counts_its_own(self):
        for _ in range(5):
            self.assertEqual(self.ana.post(URL, HOME, format="json").status_code, 201)

        sixth = self.ana.post(URL, HOME, format="json")

        self.assertEqual(sixth.status_code, 409)
        self.assertEqual(
            sixth.json(), {"detail": "Ya tienes 5 direcciones. Borra una para guardar otra."}
        )
        self.assertEqual(Address.objects.filter(account_id=ANA).count(), 5)
        self.assertEqual(with_key(CARLA).post(URL, HOME, format="json").status_code, 201)

    def test_the_count_is_taken_with_the_account_locked(self):
        """Two requests at once queue on the row of the account, so they cannot both be fifth."""
        users = get_user_model().objects
        with mock.patch.object(users, "select_for_update", wraps=users.select_for_update) as lock:
            self.ana.post(URL, HOME, format="json")

        lock.assert_called_once_with()

    def test_without_a_session_it_is_401(self):
        row = address(ANA)
        visitor = APIClient()

        for response in (
            visitor.get(URL),
            visitor.post(URL, HOME, format="json"),
            visitor.delete(self.one(row)),
            visitor.get(BILLING),
            visitor.put(BILLING, {"direccion": row.pk}, format="json"),
        ):
            self.assertEqual(response.status_code, 401)
        self.assertEqual(Address.objects.count(), 1)

    def test_the_session_of_the_browser_cannot_write_without_csrf(self):
        row = address(ANA)
        client = browser()
        open_session(client, ANA)

        for response in (
            client.post(URL, HOME, format="json"),
            client.patch(self.one(row), {"calle": "Otra"}, format="json"),
            client.delete(self.one(row)),
            client.put(BILLING, {"direccion": row.pk}, format="json"),
            client.delete(BILLING),
        ):
            self.assertEqual(response.status_code, 403)
        self.assertEqual(Address.objects.get().street, "Carranza 200")
        self.assertFalse(BillingProfile.objects.exists())


class BillingTests(AccountsCase):
    def setUp(self):
        super().setUp()
        self.home = address(ANA, "Casa")
        self.office = address(ANA, "Oficina")

    def choose(self, row):
        return self.ana.put(BILLING, {"direccion": row}, format="json")

    def flags(self):
        rows = self.ana.get(URL).json()["direcciones"]
        return {row["calle"]: row["en_facturas"] for row in rows}

    def test_one_of_my_addresses_is_the_one_on_the_invoices(self):
        empty = self.ana.get(BILLING)
        self.assertEqual(empty.json(), {"direccion": None})
        self.assertEqual(empty["Cache-Control"], "private, no-store")

        self.assertEqual(self.choose(self.home.pk).json(), {"direccion": self.home.pk})
        self.assertEqual(self.flags(), {"Casa": True, "Oficina": False})

        self.assertEqual(self.choose(self.office.pk).status_code, 200)
        self.assertEqual(self.flags(), {"Casa": False, "Oficina": True})
        self.assertEqual(BillingProfile.objects.count(), 1)

        self.assertEqual(self.ana.delete(BILLING).status_code, 204)
        self.assertEqual(self.ana.get(BILLING).json(), {"direccion": None})
        self.assertEqual(self.flags(), {"Casa": False, "Oficina": False})

    def test_only_an_address_of_mine_can_be_chosen(self):
        for other in (address(CARLA).pk, address(None).pk, 999999):
            self.assertEqual(self.choose(other).status_code, 404, other)
        for bad in (None, "casa", -1, 10**30):
            response = self.choose(bad)
            self.assertEqual(response.status_code, 400, bad)
            self.assertEqual(list(response.json()), ["direccion"])
        self.assertFalse(BillingProfile.objects.exists())

    def test_the_address_on_the_invoices_is_not_deleted(self):
        self.choose(self.home.pk)

        response = self.ana.delete(self.one(self.home))

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(), {"detail": "Esa dirección está en tus facturas. Elige otra antes."}
        )
        self.assertTrue(Address.objects.filter(pk=self.home.pk).exists())

    def test_carla_never_sees_what_ana_chose(self):
        self.choose(self.home.pk)

        self.assertEqual(with_key(CARLA).get(BILLING).json(), {"direccion": None})
        self.assertEqual(with_key(CARLA).delete(BILLING).status_code, 204)
        self.assertEqual(BillingProfile.objects.count(), 1)
