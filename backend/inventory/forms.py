"""Forms for the inventory app.

The panel draws these forms with the controls of the redesign (kit/productos/form.html), so every
widget carries the Tailwind classes of its control. They live here and not in a template because
Django is the one that draws a widget; `assets/panel.css` lists this file with `@source`, which is
how Tailwind finds them. A class that is not in the redesign's kit does not belong here.
"""

import json
from decimal import Decimal
from urllib.parse import urlsplit

from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator

from inventory import packages, storage
from inventory.models import (
    Category,
    CutSpec,
    LandingPick,
    Product,
    price_per_kg_from,
    store_image_url,
)
from ventas.numeros import AmountField

# The shell of every control of the panel: 48 px tall, the control radius, the border of a control
# (never the decorative one), and text that is larger on a phone so the browser does not zoom.
CONTROL = (
    "h-12 w-full rounded-control border border-border-control bg-surface-1 text-lead text-text "
    "placeholder:text-text-muted aria-invalid:border-danger lg:text-ui"
)
TEXT = f"{CONTROL} px-4"
# Numbers keep their digits aligned. A "$" sits in the left padding of the price, and the unit of
# the others ("kg", "in") in the right one.
NUMBER = f"{CONTROL} pl-4 pr-4 tabular-nums"
NUMBER_WITH_CURRENCY = f"{CONTROL} pl-8 pr-4 tabular-nums"
NUMBER_WITH_UNIT = f"{CONTROL} pl-4 pr-11 tabular-nums"
# The arrow of a select is an icon over the right padding, so the native one goes.
SELECT = f"{CONTROL} appearance-none pr-11 pl-4"
TEXTAREA = (
    "w-full rounded-control border border-border-control bg-surface-1 px-4 py-3 text-lead "
    "text-text placeholder:text-text-muted aria-invalid:border-danger lg:text-ui"
)
# The on/off switch is a checkbox spread over its whole label, and the track and the knob are the
# span that follows it (see product_form.html).
SWITCH = (
    "peer absolute inset-0 size-full cursor-pointer appearance-none rounded-control "
    "focus-visible:outline-none"
)


# `price_per_kg` is numeric(10,2). These replace the validators of the model, so the size is said
# here too: without it a huge number ends in a server error.
PRICE_VALIDATORS = [
    MinValueValidator(Decimal("0.01"), message="El precio debe ser mayor que cero."),
    MaxValueValidator(Decimal("99999999.99"), message="Ese precio es demasiado grande."),
]


class LandingFields(forms.Form):
    """«Mostrar en la portada»: the sections a product is shown in (inventory/_portada.html).

    A browser sends nothing for unchecked boxes, so `portada_shown` says the block was on the
    page: without it (an old or hand-made post) the sections of the product are left as they are.
    """

    portada = forms.MultipleChoiceField(
        choices=LandingPick.Section.choices, required=False, label="Mostrar en la portada"
    )
    portada_shown = forms.BooleanField(required=False, widget=forms.HiddenInput)


class ProductForm(LandingFields, forms.ModelForm):
    """Product data entered by staff.

    `price_per_lb` is intentionally excluded: `Product.save()` derives it
    from `price_per_kg` on every save, so it must never be user-editable.
    """

    class Meta:
        model = Product
        field_classes = {"price_per_kg": AmountField, "stock": AmountField}
        fields = [
            "name",
            "category",
            "description",
            "price_unit",
            "price_per_kg",
            "min_quantity_kg",
            "stock",
            "is_active",
            "image_url",
        ]
        # `name` and `image_url` are TextFields, which Django draws as a <textarea> unless told
        # otherwise. `image_url` is not a URLInput: it holds a path of the store (/img/products/...)
        # and type="url" refuses a relative one.
        widgets = {
            "name": forms.TextInput(attrs={"class": TEXT}),
            "category": forms.Select(attrs={"class": SELECT}),
            "description": forms.Textarea(attrs={"class": TEXTAREA, "rows": 3}),
            "price_per_kg": forms.NumberInput(
                attrs={
                    "class": NUMBER_WITH_CURRENCY,
                    "min": "0.01",
                    "aria-describedby": "help-price_per_kg",
                }
            ),
            "price_unit": forms.Select(attrs={"class": SELECT}),
            "min_quantity_kg": forms.NumberInput(
                attrs={
                    "class": NUMBER_WITH_UNIT,
                    "min": "0",
                    "aria-describedby": "help-min_quantity_kg",
                }
            ),
            "stock": forms.NumberInput(
                attrs={
                    "class": NUMBER,
                    "min": "0",
                    "step": "0.001",
                    "aria-describedby": "help-stock",
                }
            ),
            "is_active": forms.CheckboxInput(attrs={"class": SWITCH}),
            "image_url": forms.TextInput(
                attrs={
                    "class": TEXT,
                    "inputmode": "url",
                    "autocapitalize": "none",
                    "spellcheck": "false",
                    "aria-describedby": "help-image_url",
                }
            ),
        }

    # What the number typed in the price box is "per". Only a kilo product has the three.
    PRICE_ENTRY_CHOICES = [("kg", "por kilo"), ("lb", "por libra"), ("g100", "por 100 g")]

    price_entry_unit = forms.ChoiceField(
        choices=PRICE_ENTRY_CHOICES,
        required=False,
        initial="kg",
        label="Precio escrito",
        widget=forms.Select(attrs={"class": SELECT}),
    )

    # The stock the form showed when it was opened. What the admin types in `stock` is applied as
    # the difference from this number (services.save_product), so a sale made while the form was
    # open is never overwritten. Missing (an old post): the stock found when saving.
    stock_seen = forms.DecimalField(
        required=False, max_digits=10, decimal_places=3, widget=forms.HiddenInput
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # The blank option of the select is the prompt of the design, not Django's dashes.
        self.fields["category"].empty_label = "Elige una categoría"
        # The price is the one thing a wrong value costs money on, so its messages are explicit.
        price = self.fields["price_per_kg"]
        price.label = "Precio"
        price.validators = PRICE_VALIDATORS
        price.error_messages["required"] = "Escribe el precio del producto."
        price.error_messages["invalid"] = "Escribe el precio como un número, por ejemplo 189.50."
        self.fields["price_unit"].label = "El precio es"
        # A post that leaves the unit out keeps the one the product has (kg for a new one).
        self.fields["price_unit"].required = False
        # The stock is stored with three decimals: show 15 and 7.5, not 15.000 and 7.500.
        stock = self.initial.get("stock")
        if isinstance(stock, Decimal):
            self.initial["stock"] = format(stock.normalize(), "f")
            self.initial["stock_seen"] = self.initial["stock"]

    def clean_image_url(self):
        """Keep a path of the store or the bucket address of a photo of THIS product.

        The browser uploads the photo to Storage with the admin's own session and writes its
        public address here; Django only checks it. An address that did not change is not
        checked again, so a product that already points somewhere older can still be saved.
        """
        address = (self.cleaned_data.get("image_url") or "").strip()
        if "image_url" not in self.changed_data or not address:
            return address
        if storage.is_bucket_url(address) or "://" in address or address.startswith("//"):
            try:
                return storage.check_product_photo_url(address, self.instance.pk)
            except storage.ImageRejected as error:
                raise ValidationError(str(error)) from error
        path = store_image_url(address)
        if not path or urlsplit(path).scheme:
            raise ValidationError(storage.REJECTED_URL)
        return path

    def clean_price_unit(self):
        """Refuse a new unit while a package brings the product: the package counts it in this one.

        `Product.save()` derives `stock_unit` from the price unit, and the store refuses that
        change too (`products_packed_unit`); here she reads which package it is.
        """
        unit = self.cleaned_data["price_unit"] or self.instance.price_unit
        stock_unit = "kg" if unit == Product.PriceUnit.KG else "piece"
        if self.instance.pk and stock_unit != self.instance.stock_unit:
            brought_by = packages.brought_by(self.instance)
            if brought_by:
                counted = "kilo" if self.instance.stock_unit == "kg" else "pieza"
                verb = "cuenta" if len(brought_by) == 1 else "cuentan"
                raise ValidationError(
                    f"Va dentro de {', '.join(brought_by)}, que lo {verb} por {counted}. "
                    "Quítalo de ahí antes de cambiar cómo se vende."
                )
        return unit

    def clean(self):
        """Turn the price the admin typed into the price per kilo the store keeps.

        The per-pound and per-100-g entry only makes sense for a product priced per kilo; for a
        piece or a package the number is the price of that piece or package, whatever the entry
        unit says. Nothing here lets a price through that the field refused.
        """
        cleaned = super().clean()
        price = cleaned.get("price_per_kg")
        if price is not None:
            unit = cleaned.get("price_entry_unit") or "kg"
            if cleaned.get("price_unit") != Product.PriceUnit.KG:
                unit = "kg"
            cleaned["price_per_kg"] = price_per_kg_from(price, unit)
        return cleaned


class CutSpecForm(forms.ModelForm):
    """Optional cut/packaging specification for a product, and whether it sells by pieces.

    All fields are optional so a product can be created or edited without a
    spec. When any field is filled in, `CutSpec.clean()` (thickness range
    validation) still runs through the ModelForm's `_post_clean` step.

    `sells_by_piece` is the owner's own choice (Eduardo, 2026-11-18: "no asumas"): a weight of a
    piece alone never makes the store sell a product by pieces. Turning it on needs that weight,
    because the store estimates the kilos of an order by pieces from it.
    """

    sells_by_piece = forms.BooleanField(
        required=False,
        label="Se vende por pieza",
        widget=forms.CheckboxInput(attrs={"class": "size-5 accent-sand"}),
    )

    class Meta:
        model = CutSpec
        fields = [
            "avg_piece_weight_kg",
            "thickness_min_in",
            "thickness_max_in",
            "thickness_default_in",
            "supplier",
            "presentation",
            "notes",
        ]
        widgets = {
            "avg_piece_weight_kg": forms.NumberInput(
                attrs={
                    "class": NUMBER_WITH_UNIT,
                    "min": "0",
                    "aria-describedby": "help-avg_piece_weight_kg",
                }
            ),
            "thickness_min_in": forms.NumberInput(attrs={"class": NUMBER_WITH_UNIT, "min": "0"}),
            "thickness_max_in": forms.NumberInput(attrs={"class": NUMBER_WITH_UNIT, "min": "0"}),
            "thickness_default_in": forms.NumberInput(
                attrs={"class": NUMBER_WITH_UNIT, "min": "0"}
            ),
            "supplier": forms.TextInput(attrs={"class": TEXT}),
            "presentation": forms.Select(attrs={"class": SELECT}),
            "notes": forms.Textarea(attrs={"class": TEXTAREA, "rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # "Sin definir" is how the design calls the blank choice.
        self.fields["presentation"].choices = [("", "Sin definir"), *CutSpec.Presentation.choices]
        if self.instance.product_id and not self.is_bound:
            self.initial["sells_by_piece"] = "pieces" in (self.instance.product.sale_modes or [])

    def clean(self):
        data = super().clean()
        if data.get("sells_by_piece") and not data.get("avg_piece_weight_kg"):
            self.add_error(
                "avg_piece_weight_kg", "Para venderlo por pieza escribe cuánto pesa una pieza."
            )
        return data

    def has_spec_data(self):
        """True when a field of the spec itself was filled in (a zero counts as filled in)."""
        return any(self.cleaned_data.get(name) not in (None, "", []) for name in self._meta.fields)


class PackageForm(LandingFields, forms.ModelForm):
    """A package: the product the store sells, how many it feeds and what it brings.

    The contents arrive as JSON in `lineas`, written by the builder (src/paquetes), and are
    checked by `packages.clean_lines`; `packages.save_package` writes them.
    """

    serves = forms.IntegerField(
        required=False,
        min_value=1,
        max_value=500,
        label="Personas",
        widget=forms.NumberInput(attrs={"class": TEXT, "min": "1", "max": "500"}),
    )
    lineas = forms.CharField(required=False, strip=False, widget=forms.HiddenInput)

    class Meta:
        model = Product
        field_classes = {"price_per_kg": AmountField}
        fields = ["name", "description", "category", "price_per_kg", "image_url", "is_active"]
        widgets = {
            name: ProductForm.Meta.widgets[name]
            for name in ("name", "description", "category", "image_url", "is_active")
        } | {
            "price_per_kg": forms.NumberInput(
                attrs={"class": NUMBER_WITH_CURRENCY, "min": "0.01", "step": "0.01"}
            )
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.price_unit = Product.PriceUnit.PACKAGE
        self.fields["category"].empty_label = "Elige una categoría"
        price = self.fields["price_per_kg"]
        price.label = "Precio del paquete"
        price.validators = PRICE_VALIDATORS
        price.error_messages["required"] = "Escribe el precio del paquete."
        price.error_messages["invalid"] = "Escribe el precio como un número, por ejemplo 1225."
        if self.instance.pk is None:
            self.initial.setdefault(
                "category",
                Category.objects.filter(slug="ofertas").values_list("pk", flat=True).first(),
            )

    clean_image_url = ProductForm.clean_image_url

    def clean_lineas(self):
        try:
            raw = json.loads(self.cleaned_data["lineas"])
        except (ValueError, RecursionError):
            raw = None
        return packages.clean_lines(raw)
