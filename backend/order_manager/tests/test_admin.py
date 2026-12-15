"""The Django admin of the ticket models, and the read-only window on the real order.

`ventas.admin` is tested here, with the rest of that admin: it is the page where
the real order (`panel_orders`, a Supabase view) is looked at next to the tickets that link to it.
"""

import datetime
import uuid
from decimal import Decimal

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import models
from django.test import RequestFactory, TestCase
from django.urls import reverse
from django.utils import timezone

from address.models import Address
from billing_profile.models import BillingProfile
from cart.models import Cart, CartItem
from inventory.models import Category
from order_manager import services
from order_manager.admin import OrderAdmin
from order_manager.models import Order
from product.models import Product
from ventas.models import PanelOrder
from ventas.tests.support import SalesTestCase

PHONE = "+52 444 123 4567"
# Everything a reader could rebuild the number from: the way it is stored, and its digits.
PHONE_SHAPES = (PHONE, "524441234567", "4441234567", "444 123")
# What the admin never shows of a real order: who bought it, where it goes and what was noted.
NOT_SHOWN = ("Lucía Ramírez", "Calle Secreta 12", "tocar el timbre dos veces")


def make_panel_order(phone=PHONE):
    row = PanelOrder(
        order_id=uuid.uuid4(),
        status="preparing",
        channel="mostrador",
        customer_name="Lucía Ramírez",
        customer_phone=phone,
        delivery_type="delivery",
        delivery_address={"address": "Calle Secreta 12"},
        notes="tocar el timbre dos veces",
        payment_method="cash",
        currency="MXN",
        total_mxn=Decimal("144.50"),
        created_at=timezone.now() - datetime.timedelta(hours=1),
        lines=[],
    )
    # The mirror is read-only for Django: write it the way the database would.
    models.Model.save(row, force_insert=True)
    return row


class AdminTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.superuser = get_user_model().objects.create_superuser("admin")
        cashier = get_user_model().objects.create_user("cajero")
        category = Category.objects.create(name="Res", slug="res")
        cls.arrachera = Product.objects.create(
            category=category, name="Arrachera", price_per_kg=Decimal("289.00")
        )
        cls.cart = Cart.objects.create(user=cashier)
        CartItem.objects.create(cart=cls.cart, product=cls.arrachera, quantity=Decimal("0.500"))
        cls.supabase_id = uuid.uuid4()
        cls.order = Order.objects.create(
            cart=cls.cart, total=Decimal("144.50"), supabase_order_id=cls.supabase_id
        )
        cls.address = Address.objects.create(
            street="Av. Carranza 100",
            city="San Luis Potosí",
            state="San Luis Potosí",
            country="México",
            postal_code="78000",
        )
        cls.profile = BillingProfile.objects.create(user=cashier, address=cls.address)
        cls.panel_order = make_panel_order()

    def setUp(self):
        self.client.force_login(self.superuser)

    @staticmethod
    def url(model, action, *args):
        meta = model._meta
        return reverse(f"admin:{meta.app_label}_{meta.model_name}_{action}", args=args)


class RegistrationTests(AdminTestCase):
    def test_order_is_registered_with_the_plain_register_call(self):
        self.assertTrue(admin.site.is_registered(Order))
        self.assertIsInstance(admin.site._registry[Order], OrderAdmin)

    def test_every_ticket_model_and_the_real_order_are_registered(self):
        for model in (Order, Cart, Address, BillingProfile, Product, PanelOrder):
            with self.subTest(model=model._meta.label):
                self.assertTrue(admin.site.is_registered(model))


class PagesTests(AdminTestCase):
    def test_every_changelist_and_change_page_answers_200_to_a_superuser(self):
        pages = (
            (Order, self.order.pk),
            (Cart, self.cart.pk),
            (Address, self.address.pk),
            (BillingProfile, self.profile.pk),
            (Product, self.arrachera.pk),
            (PanelOrder, self.panel_order.pk),
        )

        for model, pk in pages:
            for action, args in (("changelist", ()), ("change", (pk,))):
                with self.subTest(model=model._meta.label, page=action):
                    response = self.client.get(self.url(model, action, *args))
                    self.assertEqual(response.status_code, 200)

        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)

    def test_the_pages_that_add_something_answer_200_and_the_read_only_ones_refuse(self):
        for model in (Order, Cart, Address, BillingProfile):
            with self.subTest(model=model._meta.label):
                self.assertEqual(self.client.get(self.url(model, "add")).status_code, 200)
        for model in (Product, PanelOrder):
            with self.subTest(model=model._meta.label):
                self.assertEqual(self.client.get(self.url(model, "add")).status_code, 403)


class OrderAdminTests(AdminTestCase):
    def test_it_lists_filters_and_drills_down_by_the_day_it_was_created(self):
        model_admin = admin.site._registry[Order]

        self.assertEqual(model_admin.date_hierarchy, "created_at")
        self.assertIn("created_at", model_admin.list_filter)
        self.assertTrue({"cart", "total", "supabase_order_id"} <= set(model_admin.list_display))
        self.assertContains(self.client.get(self.url(Order, "changelist")), "144.50")

    def test_it_searches_by_the_id_of_the_real_order_even_by_its_first_eight_characters(self):
        Order.objects.create(
            cart=Cart.objects.create(user=self.cart.user),
            total=Decimal("20.00"),
            supabase_order_id=uuid.UUID(int=7),
        )
        url = self.url(Order, "changelist")

        for query in (str(self.supabase_id), str(self.supabase_id)[:8]):
            with self.subTest(query=query):
                found = self.client.get(url, {"q": query}).context["cl"].result_list
                self.assertEqual([order.pk for order in found], [self.order.pk])

        self.assertEqual(self.client.get(url, {"q": "no-such-id"}).context["cl"].result_count, 0)

    def test_the_form_of_a_new_order_takes_the_total_and_the_link(self):
        cart = Cart.objects.create(user=self.cart.user)
        link = uuid.uuid4()

        response = self.client.post(
            self.url(Order, "add"),
            {"cart": cart.pk, "total": "99.90", "supabase_order_id": str(link)},
        )

        self.assertEqual(response.status_code, 302)
        created = Order.objects.get(cart=cart)
        self.assertEqual((created.total, created.supabase_order_id), (Decimal("99.90"), link))

    def test_an_order_that_exists_keeps_its_snapshot_and_its_link(self):
        response = self.client.get(self.url(Order, "change", self.order.pk))

        # Nothing to type, so no button that says it saves; the day it was charged is shown.
        for name in ("cart", "total", "supabase_order_id", "_save", "_continue"):
            self.assertNotContains(response, f'name="{name}"')
        self.assertContains(response, "field-created_at")

        changed = self.client.post(
            self.url(Order, "change", self.order.pk),
            {"cart": Cart.objects.create(user=self.cart.user).pk, "total": "1.00"},
        )

        self.assertEqual(changed.status_code, 403)
        order = Order.objects.get(pk=self.order.pk)
        self.assertEqual((order.cart_id, order.total), (self.cart.pk, Decimal("144.50")))
        self.assertEqual(order.supabase_order_id, self.supabase_id)


class CartAdminTests(AdminTestCase):
    """A ticket that has its order is the evidence of a sale: the admin shows it and that is all."""

    def line(self, cart, product, quantity):
        """The POST of the ticket page with one new line."""
        return {
            "user": cart.user_id,
            "cartitem_set-TOTAL_FORMS": "1",
            "cartitem_set-INITIAL_FORMS": "0",
            "cartitem_set-0-cart": cart.pk,
            "cartitem_set-0-product": product.pk,
            "cartitem_set-0-quantity": quantity,
            "cartitem_set-0-sale_mode": "weight",
        }

    def test_the_ticket_page_shows_its_lines_in_an_inline(self):
        response = self.client.get(self.url(Cart, "change", self.cart.pk))

        self.assertContains(response, "Arrachera")
        self.assertContains(response, "0.500")
        self.assertEqual(len(response.context["inline_admin_formsets"]), 1)

    def test_a_ticket_without_an_order_takes_a_line(self):
        cart = Cart.objects.create(user=self.cart.user)

        response = self.client.post(
            self.url(Cart, "change", cart.pk), self.line(cart, self.arrachera, "0.250")
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(cart.cartitem_set.get().quantity, Decimal("0.250"))

    def test_a_charged_ticket_cannot_be_rewritten(self):
        page = self.client.get(self.url(Cart, "change", self.cart.pk))
        sent = self.client.post(
            self.url(Cart, "change", self.cart.pk), self.line(self.cart, self.arrachera, "9")
        )

        self.assertNotContains(page, 'name="cartitem_set-0-quantity"')
        self.assertEqual(sent.status_code, 403)
        self.assertEqual(self.cart.cartitem_set.get().quantity, Decimal("0.500"))

    def test_neither_the_order_nor_its_ticket_can_be_deleted(self):
        for model, pk in ((Order, self.order.pk), (Cart, self.cart.pk)):
            with self.subTest(model=model.__name__, way="its page"):
                url = self.url(model, "delete", pk)
                self.assertEqual(self.client.post(url, {"post": "yes"}).status_code, 403)
            with self.subTest(model=model.__name__, way="the bulk action of the list"):
                self.client.post(
                    self.url(model, "changelist"),
                    {"action": "delete_selected", "_selected_action": [pk], "post": "yes"},
                )
                self.assertTrue(model.objects.filter(pk=pk).exists())

    def test_the_ticket_of_a_product_that_is_gone_still_opens(self):
        self.arrachera.delete()

        response = self.client.get(self.url(Cart, "change", self.cart.pk))

        self.assertContains(response, "0.500")


class ProductAdminTests(AdminTestCase):
    def test_the_proxy_is_read_only_and_the_catalogue_is_edited_in_inventory(self):
        response = self.client.post(
            self.url(Product, "change", self.arrachera.pk), {"name": "Otra cosa"}
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(
            self.client.get(self.url(Product, "delete", self.arrachera.pk)).status_code, 403
        )
        self.assertEqual(Product.objects.get(pk=self.arrachera.pk).name, "Arrachera")
        self.assertContains(
            self.client.get(self.url(Product, "change", self.arrachera.pk)), "Arrachera"
        )


class PanelOrderAdminTests(AdminTestCase):
    def request(self):
        request = RequestFactory().get("/admin/")
        request.user = self.superuser
        return request

    def test_it_denies_add_change_and_delete_even_to_a_superuser(self):
        model_admin = admin.site._registry[PanelOrder]
        request = self.request()

        self.assertFalse(model_admin.has_add_permission(request))
        for obj in (None, self.panel_order):
            self.assertFalse(model_admin.has_change_permission(request, obj))
            self.assertFalse(model_admin.has_delete_permission(request, obj))

    def test_the_pages_that_write_answer_403_and_the_order_stays_as_it_was(self):
        change = self.url(PanelOrder, "change", self.panel_order.pk)
        delete = self.url(PanelOrder, "delete", self.panel_order.pk)

        self.assertEqual(self.client.get(self.url(PanelOrder, "add")).status_code, 403)
        self.assertEqual(self.client.post(change, {"status": "cancelled"}).status_code, 403)
        self.assertEqual(self.client.get(delete).status_code, 403)
        self.assertEqual(self.client.post(delete, {"post": "yes"}).status_code, 403)
        # The bulk action of the changelist is gone too, so a POST to it deletes nothing.
        self.client.post(
            self.url(PanelOrder, "changelist"),
            {
                "action": "delete_selected",
                "_selected_action": [str(self.panel_order.pk)],
                "post": "yes",
            },
        )

        self.assertEqual(PanelOrder.objects.get().status, "preparing")

    def test_the_list_shows_when_status_total_and_how_it_leaves_the_store(self):
        response = self.client.get(self.url(PanelOrder, "changelist"))

        columns = [
            name for name in response.context["cl"].list_display if name != "action_checkbox"
        ]
        self.assertEqual(columns[:4], ["created_at", "status", "total_mxn", "delivery_type"])
        for shown in ("preparing", "144.50", "delivery"):
            self.assertContains(response, shown)

    def test_the_full_phone_never_appears_in_the_changelist_only_its_last_four_digits(self):
        html = self.client.get(self.url(PanelOrder, "changelist")).content.decode()

        for shape in PHONE_SHAPES:
            with self.subTest(shape=shape):
                self.assertNotIn(shape, html)
        self.assertIn("4567", html)

    def test_the_detail_page_masks_the_phone_and_leaves_out_name_address_and_notes(self):
        html = self.client.get(self.url(PanelOrder, "change", self.panel_order.pk)).content.decode()

        for shape in PHONE_SHAPES:
            with self.subTest(shape=shape):
                self.assertNotIn(shape, html)
        for hidden in NOT_SHOWN:
            with self.subTest(hidden=hidden):
                self.assertNotIn(hidden, html)
        self.assertIn("4567", html)
        self.assertIn("preparing", html)

    def test_what_is_hidden_cannot_be_guessed_from_the_address_bar(self):
        # `?customer_phone__startswith=4` would give the phone away one digit at a time.
        changelist = self.url(PanelOrder, "changelist")

        for lookup in (
            "customer_phone__startswith",
            "customer_name__icontains",
            "delivery_address__icontains",
            "notes__icontains",
        ):
            with self.subTest(lookup=lookup):
                self.assertEqual(self.client.get(changelist, {lookup: "4"}).status_code, 400)
        self.assertEqual(self.client.get(changelist, {"status": "preparing"}).status_code, 200)

    def test_a_missing_or_short_phone_shows_no_digit_of_itself(self):
        model_admin = admin.site._registry[PanelOrder]

        for phone in (None, "", "123", "1234", "ext."):
            with self.subTest(phone=phone):
                masked = model_admin.phone_masked(make_panel_order(phone=phone))
                self.assertFalse(any(char.isdigit() for char in masked), masked)

    def test_a_long_phone_shows_its_last_four_digits_and_no_other(self):
        masked = admin.site._registry[PanelOrder].phone_masked(self.panel_order)

        self.assertEqual([char for char in masked if char.isdigit()], list("4567"))


class RecordsOfACounterSaleTests(SalesTestCase):
    """What the staff sees of the ticket and order that `record_counter_order` made."""

    def setUp(self):
        super().setUp()
        self.client.force_login(get_user_model().objects.create_superuser("admin"))
        order_id = self.gateway.create_order_staff(
            items=[{"product_id": self.store["bistec"].pk, "mode": "money", "amount": "100"}],
            customer_name="Ana",
            customer_phone="4441234567",
            delivery_type="pickup",
            delivery_address={},
            notes=None,
            channel="mostrador",
            currency="MXN",
            payment_method="cash",
            staff_ref="staff-1",
        )
        cashier = get_user_model().objects.create_user("cajero")
        self.order = services.record_counter_order(cashier=cashier, order_id=order_id)

    def test_the_order_is_in_the_list_and_has_its_page_with_the_total_and_the_store_folio(self):
        listing = self.client.get(reverse("admin:order_manager_order_changelist"))
        page = self.client.get(reverse("admin:order_manager_order_change", args=[self.order.pk]))

        self.assertContains(listing, "100.00")
        self.assertContains(listing, str(self.order.supabase_order_id))
        self.assertContains(page, "100.00")
        self.assertContains(page, str(self.order.supabase_order_id))

    def test_the_ticket_page_shows_its_line_with_the_product_and_the_half_kilo(self):
        response = self.client.get(reverse("admin:cart_cart_change", args=[self.order.cart_id]))

        self.assertContains(response, "Bistec")
        self.assertContains(response, "0.500")
        self.assertEqual(len(response.context["inline_admin_formsets"]), 1)
