"""Tests of `ventas.negocio`: the data of the store every public page shows.

The panel can change it (Ajustes, `StoreProfile`); with no row, the pages say what they always said.
"""

import datetime
from unittest import mock

from django.core.cache import cache
from django.db import DatabaseError
from django.test import SimpleTestCase, TestCase

from ventas import negocio
from ventas.models import StoreProfile


class WordsTests(SimpleTestCase):
    def test_the_days_are_said_the_way_people_say_them(self):
        for days, opened, closed in (
            ("123456", "Lunes a sábado", "Domingos y festivos, cerrado"),
            ("12345", "Lunes a viernes", "Sábados, domingos y festivos, cerrado"),
            (
                "67",
                "Sábado y domingo",
                "Lunes, martes, miércoles, jueves, viernes y festivos, cerrado",
            ),
            ("135", "Lunes, miércoles y viernes", None),
            ("1234567", "Todos los días", "Festivos, cerrado"),
        ):
            with self.subTest(days=days):
                self.assertEqual(negocio.open_days_text(days), opened)
                if closed:
                    self.assertEqual(negocio.closed_text(days, holidays=True), closed)

    def test_a_store_that_never_closes_says_so(self):
        self.assertEqual(
            negocio.closed_text("1234567", holidays=False), "También abrimos en días festivos"
        )

    def test_the_days_for_the_search_engines(self):
        self.assertEqual(negocio.schema_days("123456"), "Mo-Sa")
        self.assertEqual(negocio.schema_days("135"), "Mo,We,Fr")


class CurrentTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_without_a_row_the_store_says_what_it_always_said(self):
        self.assertEqual(negocio.current(), (negocio.NEGOCIO, negocio.HORARIO))

    def test_the_words_of_always(self):
        store, hours = negocio.NEGOCIO, negocio.HORARIO

        self.assertEqual(store["telefono"], "+52 444 271 5470")
        self.assertEqual(store["telefono_href"], "tel:+524442715470")
        self.assertEqual(store["whatsapp_href"], "https://wa.me/524442715470")
        self.assertEqual(
            (hours["dias"], hours["abre"], hours["cierra"], hours["cerrado"]),
            ("Lunes a sábado", "8:00", "17:00", "Domingos y festivos, cerrado"),
        )
        self.assertEqual(hours["schema"], "Mo-Sa 08:00-17:00")

    def test_it_is_read_once_a_minute_and_again_after_a_change(self):
        negocio.current()
        with self.assertNumQueries(0):
            negocio.current()
        StoreProfile.objects.create(**(negocio.DEFAULTS | {"opens": datetime.time(7, 30)}))
        negocio.forget()

        self.assertEqual(negocio.current()[1]["abre"], "7:30")

    def test_a_database_that_does_not_answer_does_not_close_the_store(self):
        with mock.patch.object(StoreProfile.objects, "first", side_effect=DatabaseError):
            self.assertEqual(negocio.current(), (negocio.NEGOCIO, negocio.HORARIO))
        with self.assertNumQueries(1):
            negocio.current()
