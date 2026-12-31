"""Fill the preview database with the real catalogue and synthetic orders.

    manage.py preview_seed --settings=config.settings_preview

It runs only with the preview settings (they set CARNI_PREVIEW) on SQLite. It creates the tables
first, the managed ones with `migrate` and the unmanaged mirrors of the Supabase tables straight
from their models, then writes:

- the categories and products of `supabase/seed.sql`, read by `panel.preview_catalog` (one source
  of products, S17), each with the unit seed.sql gives it: by kilo (sold by money and weight), by
  piece or by package (both sold by pieces);
- delivery zones, orders in every status and the profile of the synthetic admin. Only the
  customers and their orders are invented; their lines name real products at their real price.

With `--packages` it also writes the six packages of the shop's own posters and shows some on the
landing page, and with `--sales` four months of invented sales from the counter, the store and
WhatsApp (five years of them with `--history`), so the boards of the panel have something to draw.
Only scripts/preview.sh asks for them: the static site is exported from this same command, and what
the shop publishes is decided by its owner in the panel.

Nothing else that changes how a product looks (discounts, standard sizes, piece weights) is
seeded. Every row has a fixed key: a second run updates the catalogue and the zones and leaves the
orders it already wrote as they are. A database that holds products seed.sql does not know (an
older preview) is refused: delete the preview database file and run again.

Every person and phone number is invented; nothing comes from Supabase.
"""

import random
import uuid
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, models, transaction
from django.utils import timezone

from asistente.ejemplo import sembrar_avisos
from cuentas.ejemplo import CUENTAS, EQUIPO, sembrar_cuentas
from inventory import packages
from inventory.models import Category, Product
from panel.ajustes import DEFAULT_MAX_KILOS, DEFAULT_MAX_ORDER
from panel.models import Profile
from panel.preview_catalog import load_catalog
from ventas.ejemplo import sembrar_cobros, sembrar_compras, sembrar_cortes
from ventas.forms_mostrador import ANONYMOUS_NAME
from ventas.models import (
    DeliveryZone,
    LoyaltyCustomer,
    LoyaltySettings,
    LoyaltyTier,
    OrderRefund,
    OrderRoute,
    PanelOrder,
    ShopSettings,
    claim_order,
    finish_order,
)

# The Supabase user id of the synthetic admin the preview entry signs in.
PREVIEW_ADMIN_ID = uuid.UUID("00000000-0000-4000-8000-0000000000ad")
# Orders get ids derived from their key, so a second run finds the ones the first one wrote.
ORDER_NAMESPACE = uuid.UUID("6f1c3c1e-9a3b-4b7a-9d0e-5c0a7e1f2b3c")

# (name, from km, to km, fee)
ZONES = [
    ("Centro", "0", "3", "50.00"),
    ("Cercana", "3", "6", "90.00"),
    ("Media", "6", "10", "160.00"),
    ("Lejana", "10", "15", "210.00"),
]

# Written under the key the online store uses (ventas/payments/checkout.py).
SAMPLE_ADDRESS = "Calle Ficticia 123, Centro"

# (key, status, days ago, customer, phone, delivery type, [(product of seed.sql, kilos)])
ORDERS = [
    ("o1", "pending", 0, "Lucía Ramírez", "+52 444 000 0101", "delivery",
     [("Bistec de Res", "1.000")]),
    ("o2", "pending", 0, "Chuy Villanueva", "+52 444 000 0102", "pickup",
     [("Arrachera", "0.750")]),
    ("o3", "confirmed", 1, "Doña Carmen Ortiz", "+52 444 000 0103", "delivery",
     [("Molida de Res Especial", "2.000"), ("Pollo Entero", "1.800")]),
    ("o4", "preparing", 1, "Rafa Montoya", "+52 444 000 0104", "pickup",
     [("Rib Eye", "0.600")]),
    ("o5", "ready", 2, "Paty Domínguez", "+52 444 000 0105", "delivery",
     [("Chorizo Rojo", "0.500"), ("Pierna y Muslo", "1.500")]),
    ("o6", "delivered", 3, "Lucía Ramírez", "+52 444 000 0101", "delivery",
     [("Pierna de Cerdo sin Hueso", "3.000")]),
    ("o7", "delivered", 5, "Andrés Molina", "+52 444 000 0106", "pickup",
     [("Bistec de Res", "0.500"), ("Costilla de Cerdo", "1.000")]),
    ("o8", "cancelled", 6, "Chuy Villanueva", "+52 444 000 0102", "pickup",
     [("Chuleta de Cerdo", "1.000")]),
    ("o9", "out_for_delivery", 0, "Nora Galván", "+52 444 000 0107", "delivery",
     [("Arrachera", "1.000")]),
    ("o10", "delivered", 0, "Raúl Pineda", "+52 444 000 0108", "delivery",
     [("Bistec de Res", "1.500")]),
    ("o11", "preparing", 0, "Elena Ríos", "+52 444 000 0109", "delivery",
     [("Chorizo Rojo", "1.000"), ("Bistec de Res", "0.500")]),
    ("o12", "ready", 0, "Memo Cárdenas", "+52 444 000 0110", "pickup",
     [("Rib Eye", "1.200")]),
]  # fmt: skip

# The invented sales of `--sales`: how many days back they go (seventeen weeks: the board compares
# eight weeks with the eight before), how much each cut, channel, hour and way out weighs in the
# draw, and the orders of each day of the week, Monday first.
SALES_DAYS = 119
SALES_CUTS = {
    "Bistec de Res": 9,
    "Molida de Res Especial": 8,
    "Arrachera": 6,
    "Costilla de Cerdo": 5,
    "Pollo Entero": 5,
    "Pierna de Cerdo sin Hueso": 4,
    "Chuleta de Cerdo": 3,
    "Chorizo Rojo": 3,
    "Rib Eye": 2,
    "Pierna y Muslo": 2,
    "T-Bone": 1,
}
SALES_CHANNELS = {"mostrador": 6, "web": 3, "whatsapp": 1}
SALES_PER_WEEKDAY = (3, 3, 4, 4, 6, 8, 7)
SALES_HOURS = {9: 2, 10: 4, 11: 7, 12: 9, 13: 8, 14: 5, 15: 2, 16: 2, 17: 4, 18: 6, 19: 3}
SALES_WAYS = {"delivery": 3, "pickup": 2}
# A new customer shows up every day and may come back during the next weeks. At the counter most of
# them leave no phone.
SALES_COMES_BACK_DAYS = 45
SALES_WITHOUT_PHONE = 0.6
SALES_REFUNDED = 0.05
# Whoever leaves a phone has a name, never «cliente de ejemplo» (Eduardo, 2026-12-10).
FIRST_NAMES = (
    "Alma", "Arturo", "Berenice", "César", "Daniel", "Elena", "Ernesto", "Fernanda", "Gerardo",
    "Irma", "Javier", "Karla", "Leticia", "Manuel", "Norma", "Óscar", "Ramiro", "Silvia", "Teresa",
)  # fmt: skip
SURNAMES = (
    "Aguirre", "Bautista", "Cárdenas", "Delgado", "Espinoza", "Fuentes", "Galván", "Ibarra",
    "Juárez", "Lara", "Medina", "Navarro", "Ochoa", "Palacios", "Rangel", "Saucedo", "Tovar",
    "Urbina", "Vázquez", "Zapata", "Zúñiga",
)  # fmt: skip
# The older sales of `--history`, for the boards by the month, the half and the year: five calendar
# years up to this one. A shop that grows (how much of this year each past one sold, the last one
# first) and sells more in some months: the carne asada of September, the posadas of December.
HISTORY_GROWTH = (1, 0.8, 0.62, 0.45, 0.3)
HISTORY_MONTHS = {3: 0.75, 5: 1.15, 9: 1.25, 12: 1.5}

# The packages of the shop's posters (2026-12-22): (name, people, price, cuts, complements). A cut
# is (product of seed.sql, kilos); a complement adds its detail, and a name seed.sql does not have
# is a text, counted in kilos and never taken from the stock.
PACKAGES = [
    ("Paquete Mini", 8, "930",
     [("Alas Adobadas", 1), ("Rib Eye", 1), ("Arrachera", 1), ("Costilla de Cerdo Marinada", 1)],
     [("Queso Asadero Chico", 1, "220 g"), ("Salchicha para Asar", 1, "800 g")]),
    ("Paquete Uno", 10, "1225",
     [("T-Bone", 1), ("Rib Eye", 1), ("Arrachera", 1), ("Costilla de Cerdo Marinada", 1)],
     [("Queso Asadero Grande", 1, "450 g"), ("Salchicha para Asar", 1, "800 g"),
      ("Chistorra", 1, "500 g"), ("Cebolla Cambray", 1, "")]),
    ("Paquete Dos", 15, "1835",
     [("T-Bone", 1), ("Rib Eye", 1), ("Arrachera", 1), ("Alas Adobadas", 1),
      ("Costilla de Cerdo Marinada", 2)],
     [("Chorizo Rojo", "0.5", ""), ("Salchicha para Asar", 2, "800 g"),
      ("Queso Asadero Grande", 1, "450 g"), ("Chistorra", 1, "500 g"), ("Cebolla Cambray", 2, ""),
      ("Carbón de Mezquite", 1, "5 kg")]),
    ("Paquete Tres", 20, "2280",
     [("T-Bone", 1), ("Rib Eye", 2), ("Arrachera", 1), ("Alas Adobadas", 1),
      ("Costilla de Cerdo Marinada", 2)],
     [("Chorizo Rojo", "0.75", ""), ("Salchicha para Asar", 2, "800 g"),
      ("Queso Asadero Grande", 2, "450 g"), ("Chistorra", 2, "500 g"), ("Cebolla Cambray", 2, ""),
      ("Carbón de Mezquite", 1, "5 kg")]),
    ("Paquete Cuatro", 30, "3475",
     [("New York Strip", 2), ("Arrachera", 2), ("Rib Eye", 3), ("Costilla de Cerdo Marinada", 3),
      ("Alas Adobadas", 1)],
     [("Chorizo Rojo", 1, ""), ("Salchicha para Asar", 3, "800 g"),
      ("Queso Asadero Grande", 2, "450 g"), ("Chistorra", 2, "500 g"), ("Cebolla Cambray", 3, ""),
      ("Chile güero", 1, ""), ("Carbón de Mezquite", 2, "3.5 kg")]),
    ("Paquete Cinco", 40, "4845",
     [("T-Bone", 3), ("Arrachera", 3), ("Rib Eye", 3), ("New York Strip", 2), ("Alas Adobadas", 1),
      ("Costilla de Cerdo Marinada", 4)],
     [("Chorizo Rojo", 1, ""), ("Salchicha para Asar", 3, "800 g"),
      ("Queso Asadero Grande", 3, "450 g"), ("Chistorra", 2, "500 g"), ("Cebolla Cambray", 4, ""),
      ("Chile güero", 1, ""), ("Limón", 1, ""), ("Carbón de Mezquite", 2, "")]),
]  # fmt: skip
PACKAGE_NAMES = {name for name, *_ in PACKAGES}
# What it brings lends its photo until it has its own: a different one each, as the real page will.
PACKAGE_PHOTOS = {
    "Paquete Mini": "Alas Adobadas",
    "Paquete Uno": "Rib Eye",
    "Paquete Dos": "Arrachera",
    "Paquete Tres": "T-Bone",
    "Paquete Cuatro": "Chistorra",
    "Paquete Cinco": "New York Strip",
}
LANDING = {
    "Paquete Cinco": ["carousel"],
    "Paquete Mini": ["new"],
    "Paquete Uno": ["new"],
    "Paquete Dos": ["new"],
    "Paquete Tres": ["new"],
}


def ensure_tables():
    """Create the tables that are missing: managed ones by `migrate`, mirrors from their models."""
    # GGA: DDL for the unmanaged public mirrors only in the throwaway SQLite preview, never on a
    # database Supabase owns.
    if not getattr(settings, "CARNI_PREVIEW", False) or connection.vendor != "sqlite":
        raise CommandError(
            "ensure_tables only runs in the SQLite preview (config.settings_preview)."
        )
    all_models = apps.get_models()
    existing = set(connection.introspection.table_names())
    if any(m._meta.managed and m._meta.db_table not in existing for m in all_models):
        call_command("migrate", run_syncdb=True, interactive=False, verbosity=0)
        existing = set(connection.introspection.table_names())
    missing = [m for m in all_models if not m._meta.managed and m._meta.db_table not in existing]
    if missing:
        with connection.schema_editor() as editor:
            for model in missing:
                editor.create_model(model)
    add_missing_columns(all_models)


def add_missing_columns(all_models):
    """A preview database kept from an older version gains the columns its mirrors have now."""
    behind = []
    for model in all_models:
        if model._meta.managed:
            continue
        with connection.cursor() as cursor:
            table = connection.introspection.get_table_description(cursor, model._meta.db_table)
        names = {column.name for column in table}
        behind += [(model, f) for f in model._meta.local_concrete_fields if f.column not in names]
    if behind:
        with connection.schema_editor() as editor:
            for model, field in behind:
                editor.add_field(model, field)


def refuse_foreign_products(catalog):
    """Stop when the database already holds products or categories seed.sql does not have."""
    names = {product.name for product in catalog.products} | PACKAGE_NAMES
    foreign = sorted(set(Product.objects.values_list("name", flat=True)) - names)
    expected = {position: c.slug for position, c in enumerate(catalog.categories, start=1)}
    foreign += sorted(
        slug for pk, slug in Category.objects.values_list("pk", "slug") if expected.get(pk) != slug
    )
    if foreign:
        raise CommandError(
            "The preview database holds rows that are not in supabase/seed.sql "
            f"({', '.join(foreign[:5])}). Delete the preview database file and run again."
        )


def seed_catalog(catalog):
    """Write the categories and products of seed.sql, with the ids seed.sql gives them."""
    categories = {}
    # seed.sql truncates with RESTART IDENTITY, so its rows take the ids 1, 2, ... in order.
    for pk, category in enumerate(catalog.categories, start=1):
        categories[category.slug], _ = Category.objects.update_or_create(
            pk=pk,
            defaults={
                "name": category.name,
                "slug": category.slug,
                "image_url": category.image_url,
                "is_active": category.is_active,
                "order": category.order,
            },
        )
    products = {}
    for pk, item in enumerate(catalog.products, start=1):
        products[item.name], _ = Product.objects.update_or_create(
            pk=pk,
            defaults={
                "category": categories[item.category_slug],
                "name": item.name,
                "description": item.description,
                "price_per_kg": item.price_per_kg,
                "image_url": item.image_url,
                "stock": item.stock,
                "min_quantity_kg": item.min_quantity_kg,
                "is_active": item.is_active,
                # save() derives stock_unit and sale_modes from it, as the SELECT of seed.sql.
                "price_unit": item.price_unit,
            },
        )
    return products


def seed_zones():
    for name, from_km, to_km, fee in ZONES:
        DeliveryZone.objects.update_or_create(
            name=name,
            defaults={
                "from_km": Decimal(from_km),
                "to_km": Decimal(to_km),
                "fee": Decimal(fee),
                "is_active": True,
            },
        )


def _line(product, kilos):
    """One line of an order sold by weight, as the SQL view writes it: money and kilos as text."""
    subtotal = (Decimal(kilos) * product.price_per_kg).quantize(Decimal("0.01"))
    return {
        "product_id": product.pk,
        "product_name": product.name,
        "sale_mode": "weight",
        "quantity_kg": kilos,
        "pieces": None,
        "unit_price": str(product.price_per_kg),
        "discount": "0.00",
        "subtotal": str(subtotal),
        "note": None,
    }


def _save_order(*, order_id, created, lines, delivery_address=None, **fields):
    """Write an order in the mirror. It refuses writes from Django on purpose; the preview database
    stands in for the one that writes it in production."""
    row = PanelOrder(
        order_id=order_id,
        delivery_address=delivery_address or {},
        notes="",
        currency="MXN",
        total_mxn=sum(Decimal(line["subtotal"]) for line in lines),
        created_at=created,
        updated_at=created,
        lines=lines,
        **fields,
    )
    models.Model.save(row, force_insert=True)


def seed_orders(products, now):
    for key, status, days_ago, customer, phone, delivery, items in ORDERS:
        order_id = uuid.uuid5(ORDER_NAMESPACE, key)
        if PanelOrder.objects.filter(pk=order_id).exists():
            continue
        _save_order(
            order_id=order_id,
            status=status,
            channel="web",
            customer_name=customer,
            customer_phone=phone,
            delivery_type=delivery,
            delivery_address={"text": SAMPLE_ADDRESS} if delivery == "delivery" else None,
            payment_method="card",
            created=now - timedelta(days=days_ago, hours=1),
            lines=[_line(products[name], kilos) for name, kilos in items],
        )


def _pick(draw, weights):
    return draw.choices(list(weights), list(weights.values()))[0]


def _draw_sale(draw, day, products, names):
    """One invented sale of a day. It always takes the same draws, whether it is written or not."""
    cuts = draw.choices(names, [SALES_CUTS[name] for name in names], k=draw.randint(1, 3))
    channel = _pick(draw, SALES_CHANNELS)
    at_the_counter = channel == "mostrador"
    customer = day.toordinal() - int(draw.triangular(0, SALES_COMES_BACK_DAYS, 0))
    phone = f"+52 444 000 {customer % 10000:04d}"
    leaves_phone = draw.random() >= SALES_WITHOUT_PHONE
    way = _pick(draw, SALES_WAYS)
    return {
        "created": timezone.make_aware(
            datetime.combine(day, time(_pick(draw, SALES_HOURS), draw.randint(0, 59)))
        ),
        "channel": channel,
        "customer_phone": None if at_the_counter and not leaves_phone else phone,
        "delivery_type": "pickup" if at_the_counter else way,
        "payment_method": "efectivo" if at_the_counter else "card",
        # In the order of the draw: a set of names comes out in a different one on every run.
        "lines": [
            _line(products[name], str(Decimal(draw.randint(2, 10)) / 4))
            for name in dict.fromkeys(cuts)
        ],
    }, draw.random() < SALES_REFUNDED


def _save_refund(order_id, created, line):
    """The refund of one line that could not be delivered, as Stripe confirms it: in cents."""
    refund = OrderRefund(
        id=OrderRefund.objects.count() + 1,
        order_id=order_id,
        payment_id=0,
        amount_minor=int(Decimal(line["subtotal"]) * 100),
        currency="mxn",
        reason="Faltó producto",
        requested_by="Vista previa",
        status="succeeded",
        created_at=created,
        updated_at=created,
    )
    models.Model.save(refund, force_insert=True)


def _name_of(phone):
    """The invented customer of a phone, always the same one: the phone is who they are."""
    if phone is None:
        return ANONYMOUS_NAME
    surname, first = divmod(int(phone[-4:]), len(FIRST_NAMES))
    return f"{FIRST_NAMES[first]} {SURNAMES[surname % len(SURNAMES)]}"


def _sales_of_history(day, today):
    """How many sales an old day had: fewer the older it is, and more in the strong months."""
    growth = HISTORY_GROWTH[today.year - day.year] * HISTORY_MONTHS.get(day.month, 1)
    return max(round(SALES_PER_WEEKDAY[day.weekday()] * growth), 1)


def seed_sales(products, now, history=False):
    """Four months of delivered sales, the same ones for the same day: every day draws from its own
    date, so a second run finds its orders and a later one only adds what has happened since. With
    `history`, five years of them."""
    names = [name for name in SALES_CUTS if name in products]
    known = set(PanelOrder.objects.values_list("order_id", flat=True))
    today = timezone.localtime(now).date()
    recent = today - timedelta(days=SALES_DAYS)
    first = date(today.year - len(HISTORY_GROWTH) + 1, 1, 1) if history else recent
    for days_ago in range((today - first).days, -1, -1):
        day = today - timedelta(days=days_ago)
        draw = random.Random(day.toordinal())  # noqa: S311 - invented sales, not a secret
        many = _sales_of_history(day, today) if day < recent else SALES_PER_WEEKDAY[day.weekday()]
        for number in range(many):
            order_id = uuid.uuid5(ORDER_NAMESPACE, f"venta-{day.isoformat()}-{number}")
            sale, is_refunded = _draw_sale(draw, day, products, names)
            if order_id in known or sale["created"] > now:
                continue
            name = _name_of(sale["customer_phone"])
            _save_order(order_id=order_id, status="delivered", customer_name=name, **sale)
            if is_refunded:
                _save_refund(order_id, sale["created"], sale["lines"][0])


# What older seeds wrote and the preview database may still hold (it lives on between runs).
LEGACY_SALE = "Venta de ejemplo"
LEGACY_CUSTOMERS = {
    "Ejemplo · Paquete": "Rocío Salazar",
    "Lucía Ramírez Test": "Lucía Ramírez",
    "Mateo Ortega Test": "Chuy Villanueva",
    "Sofía Torres Test": "Doña Carmen Ortiz",
    "Diego Herrera Test": "Rafa Montoya",
    "Valeria Cruz Test": "Paty Domínguez",
    "Andrés Molina Test": "Andrés Molina",
}
LEGACY_COLLABORATORS = {
    "Ana Prueba": "Ana Ruiz",
    "Luis Prueba": "Luis Mora",
    "Marta Prueba": "Marta Salinas",
}
LEGACY_EXAMPLE_KEY = "ejemplo-segundo-lote"


def retire_legacy_names():
    """Rename the customers and collaborators an older seed named «Test» or «Prueba», and drop
    its «Ejemplo» order.

    Eduardo, 2026-12-10: «no le pongas cliente de ejemplo, ponle un nombre».
    """
    from ventas.models import OrderAssignment

    with connection.cursor() as cursor:
        for old, new in LEGACY_CUSTOMERS.items():
            cursor.execute(
                "UPDATE panel_orders SET customer_name = %s WHERE customer_name = %s", [new, old]
            )
        cursor.execute(
            "DELETE FROM panel_orders WHERE order_id = %s",
            [uuid.uuid5(ORDER_NAMESPACE, LEGACY_EXAMPLE_KEY).hex],
        )
        cursor.execute(
            "SELECT order_id, customer_phone FROM panel_orders WHERE customer_name = %s",
            [LEGACY_SALE],
        )
        named = [(_name_of(phone), order_id) for order_id, phone in cursor.fetchall()]
        cursor.executemany("UPDATE panel_orders SET customer_name = %s WHERE order_id = %s", named)
        cursor.executemany(
            "UPDATE panel_orders SET staff_ref = %s WHERE staff_ref = %s",
            [(new, old) for old, new in LEGACY_STAFF.items()],
        )
    for old, new in LEGACY_COLLABORATORS.items():
        OrderAssignment.objects.filter(staff_name=old).update(staff_name=new)
    for old, new in LEGACY_STAFF.items():
        OrderAssignment.objects.filter(staff_ref=old).update(staff_ref=new)


# Synthetic collaborators for the ranking of the board (T5). Names are invented, never real staff.
(ANA,) = map(str, EQUIPO)
BETO, LUIS, MARTA = (str(CUENTAS[who].account_id) for who in ("beto", "luis", "marta"))
COLLABORATORS = {
    ANA: "Ana Ruiz",
    BETO: "Beto Salas",
    LUIS: "Luis Mora",
    MARTA: "Marta Salinas",
}
# The names they had before they were accounts of the store.
LEGACY_STAFF = {
    "preview-colab-ana": ANA,
    "preview-colab-luis": LUIS,
    "preview-colab-marta": MARTA,
}
# (key, collaborator, lines, kilos, hours ago it finished, minutes it took)
DISPATCHES = [
    ("d1", ANA, 4, "3.500", 2, 22),
    ("d2", ANA, 2, "1.250", 5, 18),
    ("d3", ANA, 6, "4.800", 30, 35),
    ("d4", LUIS, 3, "2.000", 3, 41),
    ("d5", LUIS, 5, "3.200", 28, 38),
    ("d6", MARTA, 1, "0.750", 4, 12),
    ("d7", MARTA, 2, "1.500", 76, 25),
    ("d8", LUIS, 4, "2.900", 120, 44),
]


def seed_dispatches(now):
    """A few finished dispatches, and the preparing order of the seed held by one of them."""
    for key, staff, lines, kilos, hours_ago, minutes in DISPATCHES:
        order_id = uuid.uuid5(ORDER_NAMESPACE, f"despacho-{key}")
        finished = now - timedelta(hours=hours_ago)
        claim_order(
            order_id,
            staff,
            staff_name=COLLABORATORS[staff],
            lines_count=lines,
            kilos=Decimal(kilos),
            now=finished - timedelta(minutes=minutes),
        )
        finish_order(order_id, now=finished)
    for key, staff, kilos, minutes in (
        ("o4", ANA, "0.600", 15),
        ("o11", BETO, "1.500", 20),
        ("o12", BETO, "1.200", 45),
    ):
        order_id = uuid.uuid5(ORDER_NAMESPACE, key)
        claim_order(
            order_id,
            staff,
            staff_name=COLLABORATORS[staff],
            lines_count=1,
            kilos=Decimal(kilos),
            now=now - timedelta(minutes=minutes),
        )
        if key == "o12":
            finish_order(order_id, now=now - timedelta(minutes=25))


def seed_routes(now):
    """Luis delivers today: an order on the road and another one already handed over."""
    for key, left, arrived in (("o9", 25, None), ("o10", 50, 30)):
        OrderRoute.objects.get_or_create(
            order_id=uuid.uuid5(ORDER_NAMESPACE, key),
            defaults={
                "staff_ref": LUIS,
                "staff_name": COLLABORATORS[LUIS],
                "left_at": now - timedelta(minutes=left),
                "delivered_at": now - timedelta(minutes=arrived) if arrived else None,
            },
        )


# Rule 2 in the preview: paid orders short of stock, with real-sounding customers (Eduardo,
# 2026-12-10: never "cliente de ejemplo"). The stock decides where each one shows, as in the
# store: Mariana's order is covered by the stock on hand and sits on the kanban; Don Toño and
# Lupita ask for more than the shelf holds, so they wait in «Monitoreo del segundo lote».
# (key, customer, phone, delivery, product, kilos ordered, kilos short, hours ago)
SECOND_BATCH = [
    ("segundo-lote-mariana", "Mariana Cázares", "+52 444 000 0201", "pickup",
     "Rib Eye", "1.500", "0.750", 1),
    ("segundo-lote-don-tono", "Don Toño Ramírez", "+52 444 000 0202", "delivery",
     "Chamorro de Cerdo", "8.000", "8.000", 7),
    ("segundo-lote-lupita", "Lupita Hernández", "+52 444 000 0203", "pickup",
     "Espinazo de Cerdo", "6.000", "6.000", 3),
]  # fmt: skip


def seed_second_batch(products, now):
    """Paid orders flagged second batch. The store only flags a product that tracks its stock, so
    the preview turns that on for the products these orders name (their stock is left as is)."""
    Product.objects.filter(pk__in=[products[row[4]].pk for row in SECOND_BATCH]).update(
        track_stock=True
    )
    for key, customer, phone, delivery, name, kilos, short, hours_ago in SECOND_BATCH:
        order_id = uuid.uuid5(ORDER_NAMESPACE, key)
        if PanelOrder.objects.filter(pk=order_id).exists():
            continue
        product = products[name]
        subtotal = (Decimal(kilos) * product.price_per_kg).quantize(Decimal("0.01"))
        created = now - timedelta(hours=hours_ago)
        row = PanelOrder(
            order_id=order_id,
            status="confirmed",
            channel="web",
            customer_name=customer,
            customer_phone=phone,
            delivery_type=delivery,
            delivery_address={"text": SAMPLE_ADDRESS} if delivery == "delivery" else {},
            notes="",
            payment_method="tarjeta",
            currency="MXN",
            total_mxn=subtotal,
            created_at=created,
            updated_at=created,
            lines=[
                {
                    "product_id": product.pk,
                    "product_name": product.name,
                    "sale_mode": "weight",
                    "quantity_kg": kilos,
                    "pieces": None,
                    "unit_price": str(product.price_per_kg),
                    "discount": "0.00",
                    "subtotal": str(subtotal),
                    "note": None,
                }
            ],
            second_batch=True,
            shortfalls=[
                {"product_id": product.pk, "product_name": product.name, "short_qty": short}
            ],
        )
        models.Model.save(row, force_insert=True)


def seed_admin():
    if not Profile.objects.filter(pk=PREVIEW_ADMIN_ID).exists():
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO profiles (id, role) VALUES (%s, %s)",
                [PREVIEW_ADMIN_ID.hex, Profile.ADMIN],
            )


# The same opening-balance row as supabase/seed.sql and migration 20261128000001 (datos).
OPENING_REASON = "adjustment"
OPENING_NOTE = "saldo inicial: stock que existía antes del libro"
OPENING_STAFF = "seed"
# The purchases of the preview: this many lots of this many kilos.
SAMPLE_LOTS, SAMPLE_LOT = 12, Decimal("10.000")


# The affiliate plan of the preview: off, with the three levels Eduardo named by a week of spend.
# The points of each one are an example until the owner answers the form.
SAMPLE_LEVELS = (("Nivel 1", "0", "1"), ("Nivel 2", "5000", "2"), ("Nivel 3", "10000", "3"))
SAMPLE_ACCOUNTS = (("Lucía Herrera", 1240), ("Mateo Rangel", 85), ("Rosa Elena Cruz", 0))


def seed_shop_rules():
    """The row the real table is born with, so the counter asks about a slip here too."""
    ShopSettings.objects.get_or_create(
        pk=True,
        defaults={
            "order_min_mxn": Decimal("50"),
            "order_max_mxn": DEFAULT_MAX_ORDER,
            "max_line_weight_kg": DEFAULT_MAX_KILOS,
        },
    )


def seed_affiliate_plan():
    """Write the plan once, so a change made by hand in the preview stays."""
    if LoyaltySettings.objects.exists():
        return
    models.Model.save(LoyaltySettings(pk=True, is_active=False), force_insert=True)
    for number, (name, spend, percent) in enumerate(SAMPLE_LEVELS, start=1):
        tier = LoyaltyTier(
            pk=number, name=name, min_spend_mxn=Decimal(spend), earn_pct=Decimal(percent)
        )
        models.Model.save(tier, force_insert=True)
    for name, points in SAMPLE_ACCOUNTS:
        user_id = uuid.uuid5(ORDER_NAMESPACE, f"cuenta-{name}")
        account = LoyaltyCustomer(user_id=user_id, full_name=name, points=points)
        models.Model.save(account, force_insert=True)


def seed_packages(products):
    """Write the packages of the posters through the same rules the panel uses."""
    category = Category.objects.get(slug="ofertas")
    for name, serves, price, cuts, extras in PACKAGES:
        raw = [{"product": products[cut].pk, "amount": amount} for cut, amount in cuts]
        for extra, amount, detail in extras:
            product = products.get(extra)
            raw.append(
                {
                    "product": product.pk if product else None,
                    "name": extra,
                    "amount": amount,
                    "unit": "kg",
                    "detail": detail,
                    "is_extra": True,
                }
            )
        package = Product.objects.filter(name=name).first() or Product(name=name)
        package.category = category
        package.price_per_kg = Decimal(price)
        package.description = f"Todo para asar: {', '.join(cut.lower() for cut, _ in cuts)}."
        package.image_url = products[PACKAGE_PHOTOS[name]].image_url
        packages.save_package(package, serves, packages.clean_lines(raw))
        packages.save_picks(package, LANDING.get(name, []))


PACKAGE_ORDER_KEY = "ejemplo-paquete"


def seed_package_order(now):
    """One paid order of two packages, with the copy of what they bring, as the store writes it."""
    order_id = uuid.uuid5(ORDER_NAMESPACE, PACKAGE_ORDER_KEY)
    if PanelOrder.objects.filter(pk=order_id).exists():
        return
    package = Product.objects.get(name="Paquete Uno")
    subtotal = 2 * package.price_per_kg
    row = PanelOrder(
        order_id=order_id,
        status="confirmed",
        channel="web",
        customer_name=LEGACY_CUSTOMERS["Ejemplo · Paquete"],
        customer_phone="+52 444 000 0198",
        delivery_type="pickup",
        delivery_address={},
        notes="Cada paquete en su bolsa, por favor.",
        payment_method="tarjeta",
        currency="MXN",
        total_mxn=subtotal,
        created_at=now - timedelta(minutes=30),
        updated_at=now - timedelta(minutes=30),
        lines=[
            {
                "product_id": package.pk,
                "product_name": package.name,
                "sale_mode": "pieces",
                "quantity_kg": "0.000",
                "pieces": 2,
                "unit_price": str(package.price_per_kg),
                "discount": "0.00",
                "subtotal": str(subtotal),
                "note": "Todo para asar el sábado",
                "components": [
                    {
                        "product_id": line.product_id,
                        "name": line.title,
                        "amount": f"{line.amount:.3f}",
                        "unit": line.unit,
                        "detail": line.detail,
                        "is_extra": line.is_extra,
                    }
                    for line in packages.contents(package)
                ],
            }
        ],
    )
    models.Model.save(row, force_insert=True)


def number_orders():
    """The number of the day of each order, by the time it was paid. In the store the database
    gives it when the order is born; here the orders are written in any order."""
    orders = [
        (pk, timezone.localdate(created), number)
        for pk, created, number in PanelOrder.objects.order_by(
            "created_at", "order_id"
        ).values_list("order_id", "created_at", "daily_number")
    ]
    last = {}
    for _, day, number in orders:
        last[day] = max(number or 0, last.get(day, 0))
    rows = []
    for pk, day, number in orders:
        if number is None:
            last[day] += 1
            rows.append((last[day], pk.hex))
    with connection.cursor() as cursor:
        cursor.executemany("UPDATE panel_orders SET daily_number = %s WHERE order_id = %s", rows)


def seed_ledger():
    """One opening-balance row per product whose ledger does not add up to its stock (rule 4:
    products.stock = sum(stock_movements)). A second run finds it adding up and writes nothing."""
    from django.db.models import Sum

    from ventas.models import StockMovement

    sums = dict(
        StockMovement.objects.values("product_id")
        .annotate(total=Sum("delta"))
        .values_list("product_id", "total")
    )
    now, rows, lots = timezone.now(), [], 0
    for product in Product.objects.order_by("pk"):
        missing = product.stock - sums.get(product.pk, 0)
        if missing > SAMPLE_LOT and lots < SAMPLE_LOTS and product.stock_unit != "piece":
            # Part of the stock came in a lot, so the history has purchases with their cost.
            lots += 1
            missing -= SAMPLE_LOT
            rows.append(
                StockMovement(
                    product_id=product.pk,
                    delta=SAMPLE_LOT,
                    reason="purchase",
                    lot_id=lots,
                    note="Compra de ejemplo",
                    staff_ref=OPENING_STAFF,
                    created_at=now - timedelta(days=2 * lots, hours=3),
                )
            )
        if missing:
            rows.append(
                StockMovement(
                    product_id=product.pk,
                    delta=missing,
                    reason=OPENING_REASON,
                    note=OPENING_NOTE,
                    staff_ref=OPENING_STAFF,
                    created_at=now - timedelta(days=60),
                )
            )
    StockMovement.objects.bulk_create(rows)


class Command(BaseCommand):
    help = "Create the preview tables and fill them with the real catalogue (preview only)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--packages",
            action="store_true",
            help="Also write the packages of the shop's posters (local preview only).",
        )
        parser.add_argument(
            "--sales",
            action="store_true",
            help="Also write four months of invented sales for the boards (local preview only).",
        )
        parser.add_argument(
            "--history",
            action="store_true",
            help="With --sales, write five years of them (local preview only).",
        )

    def handle(self, *args, **options):
        if not getattr(settings, "CARNI_PREVIEW", False) or connection.vendor != "sqlite":
            raise CommandError(
                "preview_seed only runs with --settings=config.settings_preview on SQLite."
            )
        catalog = load_catalog()
        ensure_tables()
        refuse_foreign_products(catalog)
        now = timezone.now()
        with transaction.atomic():
            products = seed_catalog(catalog)
            seed_zones()
            retire_legacy_names()
            seed_orders(products, now)
            seed_second_batch(products, now)
            if options["packages"]:
                seed_packages(products)
                seed_package_order(now)
            if options["sales"]:
                seed_sales(products, now, options["history"])
            sembrar_cobros()
            if options["sales"]:
                sembrar_cortes(now)
            seed_dispatches(now)
            seed_routes(now)
            seed_ledger()
            sembrar_compras()
            seed_shop_rules()
            seed_affiliate_plan()
            seed_admin()
            sembrar_cuentas(lambda name, kilos: _line(products[name], kilos))
            sembrar_avisos(now)
            number_orders()
        if options["verbosity"]:
            self.stdout.write(
                f"Preview data ready: {Product.objects.count()} products from supabase/seed.sql, "
                f"{PanelOrder.objects.count()} orders."
            )
