"""Tests of the page of the cash close: who opens it, what it shows and what it keeps."""

import csv
import uuid
from decimal import Decimal

from django.contrib.messages import get_messages
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format

from cuentas.models import Trabajador
from ventas.models import CashClose, PanelOrder
from ventas.tests.support import SalesTestCase


def today():
    """The day of the week as the page writes it: «miércoles»."""
    return date_format(timezone.localtime(), "l").lower()


class ClosePageTests(SalesTestCase):
    def setUp(self):
        super().setUp()
        self.url = reverse("ventas:corte")
        self.send_to = reverse("ventas:corte_cerrar")

    def sale(self, total, method="efectivo", **fields):
        order = PanelOrder(
            order_id=uuid.uuid4(),
            status=fields.pop("status", "confirmed"),
            channel=fields.pop("channel", "mostrador"),
            delivery_type="pickup",
            payment_method=method,
            currency="MXN",
            total_mxn=Decimal(total),
            created_at=fields.pop("created_at", timezone.now()),
            **fields,
        )
        models.Model.save(order, force_insert=True)
        return order

    def send(self, **typed):
        page = self.client.get(self.url)
        sent = {
            "number": page.context["opened"].number,
            "seen": page.context["opened"].seen,
            "opening_cash": "0",
            "cash_out": "0",
            "counted_efectivo": "0",
            **typed,
        }
        return self.client.post(self.send_to, sent)

    def test_new_sale_leads_to_it(self):
        self.assertContains(self.client.get(reverse("ventas:nueva")), f'href="{self.url}"')

    def test_it_shows_what_there_should_be_by_each_way_of_paying(self):
        self.sale("5200.00")
        self.sale("3200.00", "tarjeta")

        page = self.client.get(self.url)
        self.assertContains(page, "$5,200.00")
        self.assertContains(page, "$3,200.00")
        self.assertContains(page, "$8,400.00")
        self.assertContains(page, "N.º 1")

    def test_closing_keeps_it_and_shows_the_result(self):
        self.sale("5200.00")
        self.sale("3200.00", "tarjeta")

        answer = self.send(counted_efectivo="5,150", counted_tarjeta="$3,200.00", note="Hubo cola")
        done = CashClose.objects.get()
        self.assertRedirects(answer, reverse("ventas:corte_hecho", args=[done.number]))
        self.assertEqual(done.closed_by, str(self.admin_id))
        self.assertEqual(done.difference, Decimal("-50.00"))
        page = self.client.get(answer.url)
        self.assertContains(page, "Faltaron $50.00")
        self.assertContains(page, "Hubo cola")

    def test_it_lists_the_sales_that_enter_and_tells_the_online_ones_apart(self):
        sale = self.sale("120.00", daily_number=9, customer_name="Rocío Salazar")
        web = self.sale("800.00", None, channel="web")

        page = self.client.get(self.url)
        self.assertContains(page, reverse("ventas:pedido_detalle", args=[sale.pk]))
        self.assertContains(page, "Rocío Salazar")
        self.assertContains(page, "$800.00")
        self.send(counted_efectivo="120")
        # What happens later does not change a close already made.
        models.QuerySet(PanelOrder).filter(pk=web.pk).update(status="cancelled")
        done = self.client.get(reverse("ventas:corte_hecho", args=[1]))
        self.assertContains(done, reverse("ventas:pedido_detalle", args=[sale.pk]))
        self.assertContains(done, "$800.00")

    def test_it_says_who_charged_in_an_open_close_and_in_one_already_made(self):
        ana = Trabajador.objects.create(account_id=uuid.uuid4(), name="Ana Ruiz")
        self.sale("300.00", staff_ref=str(ana.account_id))
        self.sale("100.00", "tarjeta")

        self.assertContains(self.client.get(self.url), "Ana Ruiz")
        self.send(counted_efectivo="300")
        done = self.client.get(reverse("ventas:corte_hecho", args=[1]))
        self.assertContains(done, "Ana Ruiz")
        self.assertContains(done, "75 %")

    def test_the_closes_before_this_one_are_listed_with_their_result(self):
        self.sale("100.00")
        self.send(counted_efectivo="80")

        page = self.client.get(self.url)
        self.assertContains(page, "Cortes de caja anteriores")
        self.assertContains(page, reverse("ventas:corte_hecho", args=[1]))
        self.assertContains(page, "Faltaron $20.00")
        self.assertContains(page, f"Llevas <b>0 %</b> de un {today()} normal ($100.00).")

    def test_a_close_already_made_is_compared_and_leads_to_the_others(self):
        self.sale("100.00")
        self.send(counted_efectivo="100")
        self.sale("150.00")
        self.send(counted_efectivo="150")

        first, second = (
            self.client.get(reverse("ventas:corte_hecho", args=[number])) for number in (1, 2)
        )
        self.assertContains(second, f"<b>50 % más</b> que un {today()} normal ($100.00).")
        self.assertContains(second, 'rel="prev"')
        self.assertNotContains(second, 'rel="next"')
        self.assertContains(first, 'rel="next"')
        self.assertNotContains(first, "normal")

    def test_a_sale_cancelled_after_its_close_shows_as_money_returned(self):
        sale = self.sale("120.00")
        self.send(counted_efectivo="120")
        models.QuerySet(PanelOrder).filter(pk=sale.pk).update(status="cancelled")

        page = self.client.get(self.url)
        self.assertContains(page, "1 devolución")
        self.assertContains(page, "-$120.00")

    def test_the_amounts_of_the_page_are_not_taken_from_the_browser(self):
        self.sale("5200.00")

        self.send(counted_efectivo="10", expected="10", total="10")
        self.assertEqual(CashClose.objects.get().difference, Decimal("-5190.00"))

    def test_what_is_wrong_is_said_and_nothing_is_kept(self):
        self.sale("100.00")
        for typed, told in (
            ({"counted_efectivo": ""}, "Escribe cuánto efectivo contaste."),
            ({"counted_efectivo": "1,5"}, "Escribe un número"),
            ({"counted_efectivo": "-3"}, "mayor o igual a 0"),
            ({"cash_out": "80"}, "Escribe para qué se sacó."),
            ({"seen": "cualquier cosa"}, "Vuelve a abrir esta página"),
        ):
            with self.subTest(typed=typed):
                page = self.send(**typed)
                self.assertContains(page, told, status_code=400)
                self.assertFalse(CashClose.objects.exists())

    def test_what_was_typed_stays_when_something_is_wrong(self):
        page = self.send(counted_efectivo="1,234.50", cash_out="80")

        self.assertContains(page, 'value="1,234.50"', status_code=400)

    def test_sending_it_twice_makes_one_close_and_says_so(self):
        self.sale("100.00")
        opened = self.client.get(self.url).context["opened"]
        sent = {
            "number": opened.number,
            "seen": opened.seen,
            "opening_cash": "0",
            "cash_out": "0",
            "counted_efectivo": "100",
        }
        self.client.post(self.send_to, sent)
        again = self.client.post(self.send_to, sent)

        self.assertRedirects(again, self.url)
        self.assertEqual(CashClose.objects.count(), 1)
        self.assertIn(
            "mientras contabas", " ".join(str(m) for m in get_messages(again.wsgi_request))
        )

    def test_a_close_that_does_not_exist_is_not_found(self):
        self.assertEqual(self.client.get(reverse("ventas:corte_hecho", args=[7])).status_code, 404)

    def sheet(self):
        """The rows of the sheet, each as a dictionary by the name of its column."""
        response = self.client.get(reverse("ventas:corte_excel"))
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        text = response.content.decode("utf-8")
        self.assertTrue(text.startswith("\ufeff"), "without the mark Excel breaks the accents")
        return list(csv.DictReader(text.removeprefix("\ufeff").splitlines()))

    def test_the_sheet_for_excel_has_a_row_for_each_close(self):
        self.sale("300.00")
        self.sale("200.00", "tarjeta")
        self.sale("800.00", None, channel="web")
        self.send(
            opening_cash="500",
            cash_out="100",
            cash_out_reason="Hielo",
            counted_efectivo="650",
            counted_tarjeta="200",
        )
        self.sale("50.00")
        self.send(counted_efectivo="450")

        first, second = self.sheet()
        kept = CashClose.objects.get(number=1)
        self.assertEqual(
            first,
            {
                "Corte de caja": "1",
                "Desde": f"{timezone.localtime(kept.since):%Y-%m-%d %H:%M}",
                "Hasta": f"{timezone.localtime(kept.until):%Y-%m-%d %H:%M}",
                "Cerró": kept.closed_by_name,
                "Vendido en la tienda": "500.00",
                "Efectivo": "300.00",
                "Terminal": "200.00",
                "Transferencias": "0.00",
                "Dólares en efectivo (US$)": "0.00",
                "Sin indicar": "0.00",
                "Pagado en línea": "800.00",
                "Abrió con": "500.00",
                "Se sacó": "100.00",
                "Para qué": "Hielo",
                "Debía haber en la caja": "700.00",
                "Se contó en la caja": "650.00",
                "Diferencia": "-50.00",
                "Nota": "",
            },
        )
        self.assertEqual((second["Corte de caja"], second["Efectivo"]), ("2", "50.00"))

    def test_what_someone_wrote_never_runs_as_a_formula(self):
        self.send(note="=1+1", cash_out="10", cash_out_reason="+gas")

        (row,) = self.sheet()
        self.assertEqual((row["Nota"], row["Para qué"]), ("'=1+1", "'+gas"))

    def test_the_sheet_is_offered_next_to_the_closes(self):
        link = f'href="{reverse("ventas:corte_excel")}"'
        self.assertNotContains(self.client.get(self.url), link)
        self.send()
        self.assertContains(self.client.get(self.url), link)
