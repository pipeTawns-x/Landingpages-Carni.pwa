"""What Ajustes (/panel/ajustes/) can change: its sections, and a form for each one that saves.

Every form opens with what is in force (`current`) and writes it (`save`) through the door the
database gives the panel: `StoreProfile` is Django's own, the minimums go through
`set_store_minimums`, the exchange rate through `set_manual_fx_rate`, and Django may update
`shop_settings` and `delivery_zones`. Nothing here is a control that does nothing.
"""

import re
from dataclasses import dataclass
from decimal import Decimal
from itertools import pairwise

from django import forms
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from asistente import resumen
from cuentas import equipo
from ventas import negocio, services
from ventas.models import DeliveryZone, ShopSettings, StoreProfile, StoreSettings
from ventas.numeros import AmountField

# The defaults of `public.shop_settings`, shown while its one row has no value.
DEFAULT_MAX_ORDER = Decimal("20000")
DEFAULT_MAX_KILOS = Decimal("30")
PAYMENT_TIMES = (
    (30, "30 minutos"),
    (60, "1 hora"),
    (120, "2 horas"),
    (360, "6 horas"),
    (1440, "1 día"),
)
REQUIRED = "Este dato es obligatorio."
MOST_ZONES = 40


def plain(value):
    """An amount without the zeros it does not need: 150.00 is «150» and 5.50 is «5.5»."""
    return format(Decimal(value).normalize(), "f")


def money(value):
    amount = Decimal(value)
    return f"${amount:,.0f}" if amount == amount.to_integral_value() else f"${amount:,.2f}"


def _entry(**attrs):
    return forms.TextInput(attrs={"class": "aj-entrada", "autocomplete": "off", **attrs})


def _amount(label, *, help_text="", floor=0, top=None, digits=12, places=2, required=True):
    return AmountField(
        label=label,
        help_text=help_text,
        required=required,
        min_value=Decimal(floor),
        max_value=top,
        max_digits=digits,
        decimal_places=places,
        widget=_entry(inputmode="decimal"),
        error_messages={"required": REQUIRED, "invalid": "Escribe un número, por ejemplo 150."},
    )


def _write_shop_settings(staff_ref, **values):
    """Change only these rules. The row is there since its migration, so this updates it."""
    values |= {"updated_by": staff_ref, "updated_at": timezone.now()}
    if not ShopSettings.objects.filter(pk=True).update(**values):
        ShopSettings.objects.create(**values)


# ---------- Tienda ----------


class PhoneField(forms.CharField):
    """Ten digits, typed with spaces, with dashes or with the +52 in front."""

    widget = forms.TextInput

    def to_python(self, value):
        typed = re.sub(r"[\s().-]", "", super().to_python(value))
        digits = re.sub(r"^\+?52(?=\d{10}$)", "", typed)
        if typed and not re.fullmatch(r"\d{10}", digits):
            raise forms.ValidationError("Escribe los 10 dígitos del número.")
        return digits


def spaced(phone):
    return f"{phone[:3]} {phone[3:6]} {phone[6:]}"


class StoreForm(forms.Form):
    """The data of the store that every public page, the ticket and the search engines show."""

    DAYS = [(str(place), day) for place, day in enumerate(negocio.DAYS, start=1)]

    phone = PhoneField(
        label="Teléfono",
        help_text="El que marca el cliente.",
        widget=_entry(type="tel", inputmode="tel"),
        error_messages={"required": REQUIRED},
    )
    whatsapp = PhoneField(
        label="WhatsApp",
        help_text="A donde llegan los mensajes.",
        widget=_entry(type="tel", inputmode="tel"),
        error_messages={"required": REQUIRED},
    )
    email = forms.EmailField(
        label="Correo",
        widget=_entry(type="email", inputmode="email"),
        error_messages={"required": REQUIRED, "invalid": "Escribe un correo completo."},
    )
    street = forms.CharField(
        label="Calle y colonia",
        max_length=80,
        widget=_entry(),
        error_messages={"required": REQUIRED},
    )
    city = forms.CharField(
        label="Código postal y ciudad",
        max_length=80,
        widget=_entry(),
        error_messages={"required": REQUIRED},
    )
    open_days = forms.MultipleChoiceField(
        label="Días que abres",
        choices=DAYS,
        error_messages={"required": "Elige al menos un día."},
    )
    opens = forms.TimeField(
        label="Abre",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "class": "aj-entrada"}),
        error_messages={"required": REQUIRED, "invalid": "Escribe una hora, por ejemplo 08:00."},
    )
    closes = forms.TimeField(
        label="Cierra",
        widget=forms.TimeInput(format="%H:%M", attrs={"type": "time", "class": "aj-entrada"}),
        error_messages={"required": REQUIRED, "invalid": "Escribe una hora, por ejemplo 17:00."},
    )
    closed_on_holidays = forms.BooleanField(label="Cerrar en festivos", required=False)

    @classmethod
    def current(cls):
        row = StoreProfile.objects.first()
        data = {name: getattr(row, name) for name in negocio.DEFAULTS} if row else negocio.DEFAULTS
        phones = {name: spaced(data[name]) for name in ("phone", "whatsapp")}
        return cls(initial={**data, **phones, "open_days": list(data["open_days"])})

    def clean(self):
        data = super().clean()
        opens, closes = data.get("opens"), data.get("closes")
        if opens and closes and closes <= opens:
            self.add_error("closes", "La hora de cerrar va después de abrir.")
        return data

    def days(self):
        """The seven days for the round buttons: value, name, letter and whether it is open."""
        chosen = self["open_days"].value() or []
        return [(value, name, name[0].upper(), value in chosen) for value, name in self.DAYS]

    def save(self, staff_ref):
        data = self.cleaned_data | {"open_days": "".join(sorted(self.cleaned_data["open_days"]))}
        StoreProfile.objects.update_or_create(pk=1, defaults=data | {"updated_by": staff_ref or ""})
        negocio.forget()
        return "Listo: la tienda ya muestra estos datos."


# ---------- Pedidos ----------


class RulesForm(forms.Form):
    """What an order has to meet, and how long the store gives itself."""

    min_pickup = _amount("Mínimo al recoger", help_text="Con 0 no hay mínimo.", required=False)
    min_delivery = _amount("Mínimo a domicilio", help_text="Con 0 no hay mínimo.", required=False)
    order_max_mxn = _amount(
        "Máximo por pedido",
        help_text="Arriba de esto no se puede pagar en línea.",
        floor=100,
        top=Decimal("999999.99"),
    )
    max_line_weight_kg = _amount(
        "Máximo por corte",
        help_text="Kilos de un mismo corte en un pedido.",
        floor="0.1",
        top=Decimal("1000"),
        digits=8,
        places=3,
    )
    delivery_window_hours = forms.IntegerField(
        label="Tiempo para entregar",
        min_value=1,
        max_value=72,
        widget=_entry(inputmode="numeric"),
        error_messages={
            "required": REQUIRED,
            "invalid": "Escribe horas completas.",
            "min_value": "Escribe entre 1 y 72 horas.",
            "max_value": "Escribe entre 1 y 72 horas.",
        },
    )
    checkout_minutes = forms.IntegerField(
        label="Tiempo para pagar",
        help_text="Mientras tanto, su carne queda apartada.",
        min_value=30,
        max_value=1440,
        widget=forms.Select(choices=PAYMENT_TIMES, attrs={"class": "aj-entrada"}),
        error_messages={
            "required": REQUIRED,
            "min_value": "Elige entre 30 minutos y un día.",
            "max_value": "Elige entre 30 minutos y un día.",
        },
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("min_pickup", "min_delivery"):
            self.fields[name].error_messages["min_value"] = "Escribe 0 o más."
            self.fields[name].validators[0].message = "Escribe 0 o más."
        kept = self.initial.get("checkout_minutes")
        if kept and kept not in dict(PAYMENT_TIMES):
            choices = sorted([*PAYMENT_TIMES, (kept, f"{kept} minutos")])
            self.fields["checkout_minutes"].widget.choices = choices

    @classmethod
    def current(cls):
        rules, minimums = ShopSettings.current(), StoreSettings.current()
        return cls(
            initial={
                "min_pickup": plain(minimums.min_order_pickup),
                "min_delivery": plain(minimums.min_order_delivery),
                "order_max_mxn": plain(rules.order_max_mxn or DEFAULT_MAX_ORDER),
                "max_line_weight_kg": plain(rules.max_line_weight_kg or DEFAULT_MAX_KILOS),
                "delivery_window_hours": rules.delivery_window_hours,
                "checkout_minutes": rules.checkout_minutes,
            }
        )

    def clean(self):
        data = super().clean()
        top = data.get("order_max_mxn")
        for name in ("min_pickup", "min_delivery"):
            if name in self.errors:
                continue
            data[name] = data.get(name) or Decimal("0")
            if top is not None and data[name] > top:
                self.add_error(name, "No puede pasar del máximo por pedido.")
        return data

    def save(self, staff_ref):
        rules = dict(self.cleaned_data)
        pickup, delivery = rules.pop("min_pickup"), rules.pop("min_delivery")
        with transaction.atomic():
            # The maximum first: the door of the minimums checks them against it.
            _write_shop_settings(staff_ref, **rules)
            services.get_gateway().set_store_minimums(pickup, delivery, staff_ref)
        return "Listo: los pedidos nuevos ya siguen estas reglas."


# ---------- Envío ----------


class ZoneForm(forms.Form):
    """One ring around the shop: how far it reaches and what it costs."""

    id = forms.IntegerField(required=False, widget=forms.HiddenInput)
    name = forms.CharField(
        label="Zona",
        max_length=60,
        widget=_entry(placeholder="Nombre de la zona"),
        error_messages={"required": "Ponle un nombre a la zona."},
    )
    to_km = _amount("Hasta", floor="0.1", top=Decimal("999"), digits=5)
    fee = _amount("Costo", digits=10)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, use_required_attribute=False, **kwargs)
        self.fields["to_km"].error_messages |= {
            "required": "Escribe los kilómetros.",
            "invalid": "Escribe los kilómetros, por ejemplo 5.5.",
        }
        self.fields["fee"].validators[0].message = "Escribe 0 o más."

    @property
    def removed(self):
        return self.is_bound and self.add_prefix("quitar") in self.data

    @property
    def number(self):
        return self.prefix.removeprefix("zona-")

    @property
    def is_blank(self):
        """The row at the end that offers one more zone without any script."""
        return not any(self[name].value() for name in self.fields)


class ShippingForm(forms.Form):
    """The rings of delivery and the amount that makes it free.

    A ring only says how far it reaches: it begins where the one before ends, so two can never
    overlap nor leave a gap. A ring that is removed stays in the table, off.
    """

    gratis = forms.BooleanField(label="Envío gratis", required=False)
    free_shipping_from_mxn = _amount(
        "Gratis desde", help_text="Lo que debe sumar el pedido.", floor=1, required=False
    )

    def __init__(self, data=None, *, zones=None, **kwargs):
        super().__init__(data, **kwargs)
        self.kept = []
        if data is not None:
            numbers = [number for number in data.getlist("zona") if number.isdigit()]
            self.zones = [
                ZoneForm(
                    data,
                    prefix=f"zona-{number}",
                    empty_permitted=not data.get(f"zona-{number}-id"),
                )
                for number in numbers
            ]
            return
        rows = [
            {"id": row.pk, "name": row.name, "to_km": plain(row.to_km), "fee": plain(row.fee)}
            for row in zones or ()
        ]
        self.zones = [
            ZoneForm(initial=row, prefix=f"zona-{number}") for number, row in enumerate([*rows, {}])
        ]

    @property
    def mold(self):
        """An empty row for the script to copy; `__N__` is its number."""
        return ZoneForm(prefix="zona-__N__")

    @classmethod
    def current(cls):
        free = ShopSettings.current().free_shipping_from_mxn
        return cls(
            zones=active_zones(),
            initial={
                "gratis": free is not None,
                "free_shipping_from_mxn": plain(free) if free else "",
            },
        )

    def clean(self):
        data = super().clean()
        amount = "free_shipping_from_mxn"
        if data.get("gratis") and not data.get(amount) and amount not in self.errors:
            self.add_error(amount, "Escribe desde cuánto es gratis.")
        known = {zone.pk for zone in active_zones()}
        rows = [zone for zone in self.zones if not zone.removed]
        if not all(zone.is_valid() for zone in rows):
            raise forms.ValidationError("Revisa las zonas marcadas.")
        # The empty row at the end asks for nothing.
        kept = [zone.cleaned_data for zone in rows if zone.cleaned_data]
        if any(row["id"] and row["id"] not in known for row in kept):
            raise forms.ValidationError("Una de las zonas ya no existe. Abre Envío otra vez.")
        if len(kept) > MOST_ZONES:
            raise forms.ValidationError(f"Caben {MOST_ZONES} zonas de envío. Quita las que sobran.")
        kept.sort(key=lambda row: row["to_km"])
        if any(near["to_km"] == far["to_km"] for near, far in pairwise(kept)):
            raise forms.ValidationError("Dos zonas no pueden llegar a la misma distancia.")
        self.kept = kept
        return data

    def save(self, staff_ref):
        data = self.cleaned_data
        free = data["free_shipping_from_mxn"] if data["gratis"] else None
        with transaction.atomic():
            _write_shop_settings(staff_ref, free_shipping_from_mxn=free)
            # All off first: the database refuses two active zones that overlap, even for a moment.
            DeliveryZone.objects.filter(is_active=True).update(is_active=False)
            start = Decimal("0")
            for row in self.kept:
                values = {"name": row["name"], "from_km": start, "is_active": True}
                values |= {"to_km": row["to_km"], "fee": row["fee"]}
                if row["id"]:
                    DeliveryZone.objects.filter(pk=row["id"]).update(**values)
                else:
                    DeliveryZone.objects.create(**values)
                start = row["to_km"]
        return "Listo: el carrito ya cobra estos envíos."


def active_zones():
    return list(DeliveryZone.objects.filter(is_active=True).order_by("from_km", "pk"))


def rings(zones):
    """The zones as circles of a drawing, the farthest first so the near ones stay on top."""
    top = max((zone.to_km for zone in zones), default=None)
    return [
        {"name": zone.name, "radius": f"{16 + 88 * zone.to_km / top:.1f}", "place": place}
        for place, zone in reversed(list(enumerate(zones, start=1)))
    ]


# ---------- Dólares ----------


class ManualRateForm(forms.Form):
    """Pesos per dollar, typed by the owner (one rate per day)."""

    rate = forms.DecimalField(
        label="Pesos por dólar",
        max_digits=8,
        decimal_places=4,
        widget=_entry(inputmode="decimal", placeholder="18.50"),
        error_messages={
            "required": "El tipo de cambio es obligatorio.",
            "invalid": "Escribe un número, por ejemplo 18.50.",
            "max_digits": "Escribe un tipo de cambio de hasta 4 enteros y 4 decimales.",
            "max_decimal_places": "Usa como máximo 4 decimales.",
            "max_whole_digits": "Escribe un tipo de cambio de hasta 4 enteros y 4 decimales.",
        },
    )

    @classmethod
    def current(cls):
        return cls()

    def clean_rate(self):
        rate = self.cleaned_data["rate"]
        # The database takes up to 1,000. A slip of the finger (0.18, 1850) is far from any real
        # rate, and every price in dollars would go out wrong.
        if not 5 <= rate <= 50:
            raise forms.ValidationError("Un dólar vale entre $5 y $50. Revisa lo que escribiste.")
        return rate

    def save(self, staff_ref):
        services.get_gateway().set_manual_fx_rate(self.cleaned_data["rate"], staff_ref=staff_ref)
        return "Tipo de cambio actualizado."


# ---------- The sections ----------


@dataclass(frozen=True)
class Section:
    key: str
    label: str
    note: str
    icon: str
    tone: str
    form: type | None = None

    @property
    def url(self):
        return f"{reverse('panel:ajustes')}?seccion={self.key}"

    @property
    def template(self):
        return f"panel/parciales/ajustes_{self.key}.html"


SECTIONS = {
    section.key: section
    for section in (
        Section(
            "tienda",
            "Tienda",
            "Lo que ve el cliente en la web y en su ticket.",
            "tienda",
            "rojo",
            StoreForm,
        ),
        Section(
            "pedidos",
            "Pedidos",
            "Lo que debe cumplir un pedido y tus tiempos.",
            "venta",
            "cobre",
            RulesForm,
        ),
        Section(
            "envio", "Envío", "Hasta dónde llevas y cuánto cuesta.", "moto", "azul", ShippingForm
        ),
        Section(
            "dolares",
            "Dólares",
            "Para cobrar con tarjeta en dólares.",
            "moneda",
            "verde",
            ManualRateForm,
        ),
        Section(
            "apariencia", "Apariencia", "Cómo se ve este panel en tu pantalla.", "gota", "morado"
        ),
        Section("equipo", "Equipo", "Quién prepara los pedidos.", "persona", "cobre"),
        Section("cuenta", "Cuenta", "Quién está usando el panel.", "persona", "tinta"),
        Section("seguridad", "Seguridad", "Lo que vio el chat de la tienda.", "escudo", "rojo"),
    )
}


def _alerts_said():
    count = resumen.this_week()
    if not count:
        return "Sin avisos"
    return f"{count} aviso{'s' if count != 1 else ''} esta semana"


def _team_said():
    count = equipo.activos().count()
    if not count:
        return "Nadie todavía"
    return f"{count} persona{'s' if count != 1 else ''}"


def values(user, look, fx):
    """What each section has now, in a few words, for the index."""
    minimum = StoreSettings.current().min_order_delivery
    zones = active_zones()
    reach = (
        f"{len(zones)} zona{'s' if len(zones) != 1 else ''}, hasta {plain(zones[-1].to_km)} km"
        if zones
        else ""
    )
    # What a dollar is charged at: the rate less the safety margin.
    rate = fx.get("house_rate") if fx else None
    return {
        "tienda": negocio.current()[0]["telefono"],
        "pedidos": f"Mínimo {money(minimum)} a domicilio" if minimum else "Sin mínimo a domicilio",
        "envio": reach or "Sin envío a domicilio",
        "dolares": f"${rate:.2f}" if rate else "Sin tipo de cambio",
        "apariencia": "Sólido" if look == "solido" else "Vidrio",
        "equipo": _team_said(),
        "cuenta": user.email or "Administrador",
        "seguridad": _alerts_said(),
    }
