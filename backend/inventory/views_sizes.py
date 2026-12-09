"""The standard sizes of a product, from the panel: "a piece of 340 g costs $265" (S13).

The table `product_sizes` keeps a size as its weight, the step its price rounds to, an optional
label and an optional `fixed_price`. Without a fixed price the price is the weight times the price
per kilo (`pricing.size_price`), so changing the price per kilo reprices the size and it never
goes stale; with one, the price is exactly what the owner typed (`pricing.size_unit_price`).
These routes add, change and remove a size; each one is admin-only, takes a POST with the CSRF
token, validates on the server, and sends the admin back to the product form with a message.
"""

import re
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db import DatabaseError, IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from inventory import pricing
from inventory.models import Product
from panel.access import panel_admin_required
from ventas.models import ROUNDING_STEP_LABELS, ProductSize

DUPLICATE = "Ese gramaje ya existe en este producto."
NOT_BY_PIECE = "Activa la venta por pieza de este producto antes de darle tamaños."
SAVED = "Tamaño de {grams} g guardado."
REMOVED = "Tamaño de {grams} g quitado."
UNAVAILABLE = "No se pudo guardar el tamaño. Intenta de nuevo."

LABEL_MAX = 40
# Plain digits, or digits in groups of three with commas: the comma is a thousands separator and
# never a decimal point ("350,50" must not become 35050). ASCII digits only: `Decimal` also
# reads Arabic-Indic and full-width ones. Eight digits and two decimals at most:
# `fixed_price` is numeric(10,2).
PRICE_TEXT = re.compile(r"([0-9]{1,8}|[0-9]{1,3}(,[0-9]{3})+)(\.[0-9]{1,2})?")
MAX_PRICE = Decimal("99999999.99")
PRICE_REFUSED = (
    "Escribe el precio con punto decimal, por ejemplo 350.50: una cantidad mayor que cero, con "
    "hasta dos decimales."
)

ROUNDING_CHOICES = [(str(step), label) for step, label in ROUNDING_STEP_LABELS.items()]


class SizeForm(forms.Form):
    """What the admin types for a size: the weight in grams and how its price rounds."""

    grams = forms.IntegerField(
        min_value=1,
        max_value=pricing.MAX_SIZE_GRAMS,
        label="Gramaje",
        error_messages={
            "required": "Escribe el gramaje de la pieza.",
            "invalid": "El gramaje son gramos enteros, por ejemplo 340.",
            "min_value": "El gramaje debe ser de 1 g o más.",
            "max_value": f"El gramaje no puede pasar de {pricing.MAX_SIZE_GRAMS:,} g.",
        },
    )
    rounding_step = forms.ChoiceField(
        choices=ROUNDING_CHOICES,
        label="Redondeo del precio",
        error_messages={
            "required": "Elige a qué se redondea el precio.",
            "invalid_choice": "Ese redondeo no existe.",
        },
    )

    label = forms.CharField(
        required=False,
        max_length=LABEL_MAX,
        label="Nombre",
        error_messages={"max_length": f"El nombre puede tener hasta {LABEL_MAX} letras."},
    )
    # Text, not DecimalField: "1e3", "NaN" and "Infinity" are numbers to Decimal and not prices.
    fixed_price = forms.CharField(required=False, label="Precio de la pieza")

    def clean_rounding_step(self):
        return Decimal(self.cleaned_data["rounding_step"])

    def clean_label(self):
        """The label the owner typed, or None when it is empty (the column is nullable)."""
        return self.cleaned_data["label"].strip() or None

    def clean_fixed_price(self):
        """The price of one piece with at most two decimals and above zero, or None for none."""
        text = self.cleaned_data["fixed_price"].strip()
        if not text:
            return None
        if not PRICE_TEXT.fullmatch(text):
            raise forms.ValidationError(PRICE_REFUSED)
        price = Decimal(text.replace(",", ""))
        if price <= 0 or price > MAX_PRICE:
            raise forms.ValidationError(PRICE_REFUSED)
        return price


def sizes_enabled(product):
    """Whether the product may have sizes: priced per kilo and sold by the piece."""
    return product is not None and pricing.sells_pieces_by_kg(product)


def sizes_context(product):
    """What the product form needs to draw its block of sizes (empty when it cannot have any)."""
    context = {
        "sizes_enabled": sizes_enabled(product),
        "sizes": [],
        "size_add_url": None,
        "size_rounding_choices": ROUNDING_CHOICES,
    }
    if product is None or product.pk is None:
        return context
    context["size_add_url"] = reverse("inventory:size_add", args=[product.pk])
    if not context["sizes_enabled"]:
        return context
    for size in ProductSize.objects.filter(product=product).order_by("grams"):
        try:
            price = pricing.size_unit_price(product.price_per_kg, size)
        except pricing.PricingError:
            price = None
        context["sizes"].append(
            {
                "id": size.pk,
                "grams": size.grams,
                "weight_kg": (Decimal(size.grams) / 1000).quantize(Decimal("0.001")),
                "rounding_step": size.rounding_step,
                "label": size.label,
                "fixed_price": size.fixed_price,
                "price_is_fixed": size.fixed_price is not None,
                "price": price,
                "is_active": size.is_active,
                "update_url": reverse("inventory:size_update", args=[product.pk, size.pk]),
                "delete_url": reverse("inventory:size_delete", args=[product.pk, size.pk]),
            }
        )
    return context


def _back(product):
    return redirect("inventory:update", product_id=product.pk)


def _refuse(request, form):
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)


def _taken(product, grams, besides=None):
    others = ProductSize.objects.filter(product=product, grams=grams)
    if besides is not None:
        others = others.exclude(pk=besides.pk)
    return others.exists()


def _write(request, product, form, size=None):
    """Create the size, or change `size`, once the form and the product agree."""
    if not sizes_enabled(product):
        messages.error(request, NOT_BY_PIECE)
        return
    grams = form.cleaned_data["grams"]
    if _taken(product, grams, besides=size):
        messages.error(request, DUPLICATE)
        return
    values = {
        "grams": grams,
        "rounding_step": form.cleaned_data["rounding_step"],
        "label": form.cleaned_data["label"],
        "fixed_price": form.cleaned_data["fixed_price"],
    }
    try:
        with transaction.atomic():
            if size is None:
                ProductSize.objects.create(product=product, **values)
            else:
                for name, value in values.items():
                    setattr(size, name, value)
                size.save(update_fields=list(values))
    except IntegrityError:
        # Another save took the same weight between the check and the write.
        messages.error(request, DUPLICATE)
    except DatabaseError:
        messages.error(request, UNAVAILABLE)
    else:
        messages.success(request, SAVED.format(grams=grams))


@panel_admin_required
@require_POST
def size_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id)
    form = SizeForm(request.POST)
    if form.is_valid():
        _write(request, product, form)
    else:
        _refuse(request, form)
    return _back(product)


@panel_admin_required
@require_POST
def size_update(request, product_id, size_id):
    product = get_object_or_404(Product, pk=product_id)
    size = get_object_or_404(ProductSize, pk=size_id, product=product)
    form = SizeForm(request.POST)
    if form.is_valid():
        _write(request, product, form, size)
    else:
        _refuse(request, form)
    return _back(product)


@panel_admin_required
@require_POST
def size_delete(request, product_id, size_id):
    product = get_object_or_404(Product, pk=product_id)
    size = get_object_or_404(ProductSize, pk=size_id, product=product)
    grams = size.grams
    try:
        size.delete()
    except DatabaseError:
        messages.error(request, UNAVAILABLE)
    else:
        messages.success(request, REMOVED.format(grams=grams))
    return _back(product)
