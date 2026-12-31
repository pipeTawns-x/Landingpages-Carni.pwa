"""Account lookup by phone for counter-sale points (R12).

`find_account_by_phone` calls the Postgres door of migration 20261212000001 (a masked name, never
the full one) and never fails a sale. `sign_account_match` / `confirmed_account` tie the cashier's
confirmation to one phone and one account for a short time. The cursor and the vendor are mocked:
SQLite has no such function.
"""

import hashlib
import logging
import uuid
from unittest import mock

from django.core import signing
from django.test import SimpleTestCase

from ventas import puntos_telefono
from ventas.puntos_telefono import (
    AccountMatch,
    confirmed_account,
    find_account_by_phone,
    find_verified_account_by_phone,
    sign_account_match,
)

ACCOUNT = uuid.UUID("22222222-2222-2222-2222-222222222222")
OTHER = uuid.UUID("33333333-3333-3333-3333-333333333333")
PHONE = "4441234567"
CONNECTION = "ventas.puntos_telefono.connection"
LOOKUP = "ventas.puntos_telefono.find_account_by_phone"


def fake_connection(vendor="postgresql", row=None, error=None):
    connection = mock.MagicMock()
    connection.vendor = vendor
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = row
    if error:
        cursor.execute.side_effect = error
    return connection, cursor


class FindVerifiedAccountTests(SimpleTestCase):
    """The door of the team: only a phone proved with the code of its SMS is a match."""

    def test_it_asks_its_own_door_and_not_the_one_of_the_cashier(self):
        connection, cursor = fake_connection(row=(ACCOUNT, "Ma*** C."))
        with mock.patch(CONNECTION, connection):
            match = find_verified_account_by_phone(PHONE)
        self.assertEqual(match, AccountMatch(ACCOUNT, "Ma*** C."))
        sql, params = cursor.execute.call_args.args
        self.assertIn("public.find_verified_account_by_phone(%s)", sql)
        self.assertEqual(params, [PHONE])

    def test_nobody_when_there_is_no_row_no_postgres_or_the_door_fails(self):
        for connection, _ in (
            fake_connection(row=None),
            fake_connection(vendor="sqlite", row=(ACCOUNT, "Ma*** C.")),
            fake_connection(error=RuntimeError("the function does not exist")),
        ):
            with self.subTest(vendor=connection.vendor), mock.patch(CONNECTION, connection):
                self.assertIsNone(find_verified_account_by_phone(PHONE))


class FindAccountTests(SimpleTestCase):
    def test_returns_the_id_and_the_masked_name_when_the_function_finds_the_account(self):
        connection, cursor = fake_connection(row=(ACCOUNT, "Ma*** C."))
        with mock.patch(CONNECTION, connection):
            match = find_account_by_phone(PHONE)
        self.assertEqual(match, AccountMatch(ACCOUNT, "Ma*** C."))
        sql, params = cursor.execute.call_args.args
        self.assertIn("public.find_account_by_phone(%s)", sql)
        self.assertNotIn(PHONE, sql)
        self.assertEqual(params, [PHONE])

    def test_a_text_id_becomes_a_uuid(self):
        connection, _ = fake_connection(row=(str(ACCOUNT), "Ma*** C."))
        with mock.patch(CONNECTION, connection):
            self.assertEqual(find_account_by_phone(PHONE).id, ACCOUNT)

    def test_none_when_the_function_returns_no_row(self):
        connection, _ = fake_connection(row=None)
        with mock.patch(CONNECTION, connection):
            self.assertIsNone(find_account_by_phone(PHONE))

    def test_none_when_the_mask_is_null_because_it_is_not_confirmable(self):
        connection, _ = fake_connection(row=(ACCOUNT, None))
        with mock.patch(CONNECTION, connection):
            self.assertIsNone(find_account_by_phone(PHONE))

    def test_none_on_sqlite_without_touching_the_cursor(self):
        connection, _ = fake_connection(vendor="sqlite")
        with mock.patch(CONNECTION, connection):
            self.assertIsNone(find_account_by_phone(PHONE))
        connection.cursor.assert_not_called()

    def test_none_on_a_database_error_and_the_log_has_no_phone(self):
        connection, _ = fake_connection(error=RuntimeError(f"boom {PHONE}"))
        with (
            mock.patch(CONNECTION, connection),
            self.assertLogs("ventas.puntos_telefono", level=logging.WARNING) as logs,
        ):
            self.assertIsNone(find_account_by_phone(PHONE))
        self.assertNotIn(PHONE, "\n".join(logs.output))


class ConfirmationTokenTests(SimpleTestCase):
    def match(self, account=ACCOUNT):
        return mock.patch(LOOKUP, return_value=AccountMatch(account, "Ma*** C."))

    def test_the_token_never_carries_the_raw_account_id_or_the_phone(self):
        token = sign_account_match(PHONE, ACCOUNT)
        payload = signing.loads(token, salt=puntos_telefono.MATCH_SALT)
        for secret in (str(ACCOUNT), PHONE):
            self.assertNotIn(secret, repr(payload))
            self.assertNotIn(secret, token)
        # A digest anyone can compute would give the ten digits away by trying them all.
        for digest in payload.values():
            self.assertNotEqual(digest, hashlib.sha256(PHONE.encode()).hexdigest())
            self.assertNotEqual(digest, hashlib.sha256(str(ACCOUNT).encode()).hexdigest())

    def test_a_fresh_token_for_the_same_phone_gives_the_account(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with self.match():
            self.assertEqual(confirmed_account(token, "444 123 4567"), ACCOUNT)

    def test_a_tampered_token_gives_nothing(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with self.match():
            self.assertIsNone(confirmed_account(token[:-2] + "xx", PHONE))
            self.assertIsNone(confirmed_account("", PHONE))
            self.assertIsNone(confirmed_account(None, PHONE))

    def test_a_token_signed_with_another_salt_gives_nothing(self):
        token = signing.dumps({"p": PHONE, "a": "x"}, salt="other")
        with self.match():
            self.assertIsNone(confirmed_account(token, PHONE))

    def test_an_expired_token_gives_nothing(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with (
            self.match(),
            mock.patch.object(puntos_telefono, "MATCH_MAX_AGE", -1),
        ):
            self.assertIsNone(confirmed_account(token, PHONE))

    def test_a_token_for_another_phone_gives_nothing(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with self.match():
            self.assertIsNone(confirmed_account(token, "4449876543"))
            self.assertIsNone(confirmed_account(token, "not a phone"))

    def test_a_match_that_changed_between_lookup_and_charge_gives_nothing(self):
        token = sign_account_match(PHONE, ACCOUNT)
        with self.match(OTHER):
            self.assertIsNone(confirmed_account(token, PHONE))
        with mock.patch(LOOKUP, return_value=None):
            self.assertIsNone(confirmed_account(token, PHONE))
