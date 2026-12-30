"""Entradas y conteo, a section of Inventario: what came in and what is on the shelf.

The POST forms share the address `panel:compras`, told apart by `action`: `purchase` calls
`register_purchase` (the function applies the yield, the cost per kilo and the stock), `lot` calls
`register_lot` (a bag counted by the piece with the weight of one piece: each piece costs that
weight times the price per kilo), `count` calls `adjust_stock` (a physical count with its reason)
and `cut` calls `cut_lot` (pieces of a lot become lots of other products, listed in the formset
`salida`). Every action goes through the gateway and redirects to its own form; one with errors
draws the section again. A purchase says who it was bought from, and `supplier` corrects that name
for all of them. A GET lands in Inventario (`panel.views_redirects`).
"""

from dataclasses import dataclass

from django import forms
from django.contrib import messages
from django.db import models, transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from inventory import packages
from inventory.forms import NUMBER, SELECT, TEXT
from inventory.models import Product, ProductCost
from inventory.pricing import piece_price
from panel import inventario as pages
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import domain, services
from ventas.numeros import AmountField

MAX_AMOUNT_DIGITS = 10
SUPPLIER_MAX_LENGTH = 120
BIGINT_MAX = models.BigIntegerField.MAX_BIGINT


def _product_field():
    return forms.ModelChoiceField(
        label="Producto",
        queryset=packages.stocked().order_by("name"),
        empty_label="Elige un producto",
        widget=forms.Select(attrs={"class": SELECT}),
        error_messages={
            "required": "Elige un producto.",
            "invalid_choice": "Ese producto ya no existe.",
        },
    )


def _amount_field(label, decimals, help_text=""):
    return AmountField(
        label=label,
        max_digits=MAX_AMOUNT_DIGITS,
        decimal_places=decimals,
        help_text=help_text,
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "any", "inputmode": "decimal", "min": "0"}
        ),
        error_messages={
            "required": "Este dato es obligatorio.",
            "invalid": "Escribe un número, por ejemplo 10.5.",
            "max_digits": "El número es demasiado grande.",
            "max_decimal_places": f"Usa como máximo {decimals} decimales.",
            "max_whole_digits": "El número es demasiado grande.",
        },
    )


def _supplier_field():
    return forms.CharField(
        label="Proveedor",
        required=False,
        max_length=SUPPLIER_MAX_LENGTH,
        help_text="A quién se lo compraste. Los que ya conoces salen al escribir.",
        widget=forms.TextInput(
            attrs={
                "class": TEXT,
                "maxlength": SUPPLIER_MAX_LENGTH,
                "list": "proveedores-lista",
                "autocomplete": "off",
            }
        ),
        error_messages={"max_length": domain.message_for("invalid_supplier")},
    )


class PurchaseForm(forms.Form):
    """A lot bought from a supplier. The store checks every range again."""

    product = _product_field()
    qty = _amount_field(
        "Cantidad comprada", 3, "En kilos, o en piezas si el producto es por pieza."
    )
    total_cost = _amount_field("Costo total (MXN)", 2, "Lo que pagaste por todo el lote.")
    supplier = _supplier_field()
    yield_pct = forms.DecimalField(
        label="Rendimiento del corte (%)",
        required=False,
        max_digits=5,
        decimal_places=2,
        help_text=(
            "Lo que queda para vender de cada kilo comprado. Vacío: se queda el que ya tenía."
        ),
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "any", "inputmode": "decimal", "min": "0", "max": "100"}
        ),
        error_messages={
            "invalid": "Escribe un número, por ejemplo 80.",
            "max_decimal_places": "Usa como máximo 2 decimales.",
            "max_digits": "El rendimiento va de más de 0 a 100 %.",
            "max_whole_digits": "El rendimiento va de más de 0 a 100 %.",
        },
    )
    note = forms.CharField(
        label="Nota",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": TEXT, "maxlength": "500"}),
        error_messages={"max_length": "La nota es demasiado larga (máximo 500 caracteres)."},
    )

    def clean_qty(self):
        qty = self.cleaned_data["qty"]
        if qty <= 0:
            raise forms.ValidationError("La cantidad debe ser mayor que cero.")
        return qty

    def clean_yield_pct(self):
        value = self.cleaned_data["yield_pct"]
        if value is not None and not (0 < value <= 100):
            raise forms.ValidationError("El rendimiento va de más de 0 a 100 %.")
        return value

    def clean(self):
        data = super().clean()
        product = data.get("product")
        if data.get("yield_pct") is not None and product and product.price_unit != "kg":
            self.add_error("yield_pct", "El rendimiento solo aplica a productos por kilo.")
        return data

    def clean_total_cost(self):
        cost = self.cleaned_data["total_cost"]
        if cost < 0:
            raise forms.ValidationError("El costo no puede ser negativo.")
        return cost


class LotForm(forms.Form):
    """A bag counted by the piece: how many pieces came and what one weighed piece weighs.

    The weight becomes the standard weight of every piece of the lot, so one piece costs that
    weight times the price per kilo (odd/tasks/carrito-trifasico.md, S3-S4). The store checks
    every range again.
    """

    product = _product_field()
    pieces = forms.IntegerField(
        label="Piezas que llegaron",
        help_text="Por ejemplo 20 pollos de la bolsa.",
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "1", "inputmode": "numeric", "min": "1"}
        ),
        error_messages={
            "required": "Escribe cuántas piezas llegaron.",
            "invalid": "Las piezas son un número entero, por ejemplo 20.",
        },
    )
    piece_weight_kg = _amount_field(
        "Peso de una pieza (kg)", 3, "Pesa una sola pieza: ese peso vale para todo el lote."
    )
    total_cost = _amount_field("Costo total (MXN)", 2, "Lo que pagaste por todo el lote.")
    supplier = _supplier_field()
    note = forms.CharField(
        label="Nota",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": TEXT, "maxlength": "500"}),
        error_messages={"max_length": "La nota es demasiado larga (máximo 500 caracteres)."},
    )

    def clean_pieces(self):
        pieces = self.cleaned_data["pieces"]
        if pieces <= 0:
            raise forms.ValidationError("Las piezas deben ser al menos 1.")
        return pieces

    def clean_piece_weight_kg(self):
        weight = self.cleaned_data["piece_weight_kg"]
        if weight <= 0:
            raise forms.ValidationError("El peso de la pieza debe ser mayor que cero.")
        return weight

    def clean_total_cost(self):
        cost = self.cleaned_data["total_cost"]
        if cost < 0:
            raise forms.ValidationError("El costo no puede ser negativo.")
        return cost

    def clean(self):
        data = super().clean()
        product = data.get("product")
        if product is None:
            return data
        error = _piece_lot_product_errors(product)
        if error:
            self.add_error("product", error)
        return data


def _piece_lot_product_errors(product):
    """Why a product cannot take a piece lot, or None when it can (same rule as `register_lot`)."""
    if product.price_unit != "kg":
        return "Solo los productos con precio por kilo se registran por lote de piezas."
    if "pieces" not in (product.sale_modes or []):
        return "Activa la venta por pieza de este producto antes de registrar un lote por pieza."
    return None


class CutForm(forms.Form):
    """Despiece: which lot and how many of its pieces are cut (the products go in `salida`)."""

    source_lot = forms.IntegerField(
        label="Lote que se despieza",
        min_value=1,
        widget=forms.NumberInput(attrs={"class": NUMBER, "step": "1", "inputmode": "numeric"}),
        error_messages={
            "required": "Elige el lote que se despieza.",
            "invalid": "Elige el lote que se despieza.",
            "min_value": "Elige el lote que se despieza.",
        },
    )
    pieces = forms.IntegerField(
        label="Piezas que se despiezan",
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "1", "inputmode": "numeric", "min": "1"}
        ),
        error_messages={
            "required": "Escribe cuántas piezas se despiezan.",
            "invalid": "Las piezas son un número entero, por ejemplo 3.",
        },
    )
    note = forms.CharField(
        label="Nota",
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": TEXT, "maxlength": "500"}),
        error_messages={"max_length": "La nota es demasiado larga (máximo 500 caracteres)."},
    )

    def clean_pieces(self):
        pieces = self.cleaned_data["pieces"]
        if pieces <= 0:
            raise forms.ValidationError("Las piezas deben ser al menos 1.")
        return pieces


class CutOutputForm(forms.Form):
    """One product that comes out of the cut: how many pieces and what one weighs."""

    product = _product_field()
    pieces = forms.IntegerField(
        label="Piezas que salen",
        widget=forms.NumberInput(
            attrs={"class": NUMBER, "step": "1", "inputmode": "numeric", "min": "1"}
        ),
        error_messages={
            "required": "Escribe cuántas piezas salen.",
            "invalid": "Las piezas son un número entero, por ejemplo 6.",
        },
    )
    piece_weight_kg = _amount_field("Peso de una pieza (kg)", 3)

    def clean_pieces(self):
        pieces = self.cleaned_data["pieces"]
        if pieces <= 0:
            raise forms.ValidationError("Las piezas deben ser al menos 1.")
        return pieces

    def clean_piece_weight_kg(self):
        weight = self.cleaned_data["piece_weight_kg"]
        if weight <= 0:
            raise forms.ValidationError("El peso de la pieza debe ser mayor que cero.")
        return weight

    def clean(self):
        data = super().clean()
        product = data.get("product")
        if product is not None:
            error = _piece_lot_product_errors(product)
            if error:
                self.add_error("product", error)
        return data


class BaseCutOutputFormSet(forms.BaseFormSet):
    def clean(self):
        super().clean()
        if any(self.errors):
            return
        if not any(form.cleaned_data for form in self.forms):
            raise forms.ValidationError("Agrega al menos un producto que sale del despiece.")


CutOutputFormSet = forms.formset_factory(
    CutOutputForm, formset=BaseCutOutputFormSet, extra=3, max_num=20, validate_max=True
)


class StockCountForm(forms.Form):
    """A physical count: the stock there really is and why it differs."""

    product = _product_field()
    new_stock = _amount_field("Stock contado", 3, "Lo que hay en el refrigerador ahora.")
    reason = forms.CharField(
        label="Motivo",
        max_length=200,
        widget=forms.TextInput(attrs={"class": TEXT, "maxlength": "200"}),
        error_messages={
            "required": "Escribe por qué cambia el stock.",
            "max_length": "El motivo es demasiado largo (máximo 200 caracteres).",
        },
    )

    def clean_new_stock(self):
        stock = self.cleaned_data["new_stock"]
        if stock < 0:
            raise forms.ValidationError("El stock no puede ser negativo.")
        return stock


@dataclass(frozen=True)
class Task:
    """Something to write down in the section: its name, what it does and, if any, its form."""

    label: str
    help: str
    submit: str = ""
    action: str = ""
    form: type | None = None


TASKS = {
    "mercancia": Task(
        "Llegó mercancía",
        "Sube el stock y guarda lo que te costó.",
        "Guardar entrada",
        "purchase",
        PurchaseForm,
    ),
    "conteo": Task(
        "Conteo de stock",
        "Deja el stock en lo que contaste.",
        "Guardar conteo",
        "count",
        StockCountForm,
    ),
    "pieza": Task(
        "Llegó por pieza",
        "Una bolsa contada por piezas, con el peso de una.",
        "Guardar piezas",
        "lot",
        LotForm,
    ),
    "despiece": Task("Despiece", "Un producto se corta en otros."),
    "traspaso": Task("Traspaso", "Pasa stock de un producto a otro."),
    "disponibilidad": Task("Disponibilidad", "Lo que el cliente ve en la tienda."),
}


class SupplierNameForm(forms.Form):
    supplier = forms.IntegerField(min_value=1, max_value=BIGINT_MAX)
    name = forms.CharField(max_length=SUPPLIER_MAX_LENGTH)


def page(request, key=None, form=None, **context):
    """Entradas with one task open: the one of `?registrar=`, or the one whose form had errors."""
    key = key or request.GET.get("registrar", "")
    key = key if key in TASKS else "mercancia"
    task = TASKS[key]
    product = pages.chosen_product(request)
    if form is None and task.form:
        form = task.form(auto_id=f"{key}_%s", initial={"product": product})
    names = Product.objects.order_by("name").values("id", "name")
    suppliers = pages.suppliers()
    return pages.draw(
        request,
        "entradas",
        task_key=key,
        task=task,
        form=form,
        tasks=[
            {
                "label": one.label,
                "help": one.help,
                "url": pages.address("entradas", registrar=name),
                "current": name == key,
            }
            for name, one in TASKS.items()
        ],
        chosen=product,
        # Traspaso and Despiece move a stock, so no packages; a package can be paused like the rest.
        stocked=names.filter(package__isnull=True),
        sellable=names,
        suppliers=suppliers,
        supplier_names=sorted(one.name for one in suppliers),
        **context,
    )


def _send(request, call, success):
    """Run one write of the gateway; True when the store took it.

    `success` is what to say then, or a function that says it from what the store answered.
    """
    try:
        answer = call()
    except services.GatewayError as error:
        messages.error(request, domain.message_for(error.code))
    except services.GatewayUnavailable:
        messages.error(request, domain.UNAVAILABLE_MESSAGE)
    else:
        messages.success(request, success(answer) if callable(success) else success)
        return True
    return False


def _correct_supplier(request, gateway):
    """Correct the name of a supplier; with the name of another one, the two become one."""
    form = SupplierNameForm(request.POST)
    if form.is_valid():
        supplier_id, name = form.cleaned_data["supplier"], form.cleaned_data["name"]
        _send(
            request,
            lambda: gateway.rename_supplier(supplier_id, name),
            lambda kept: (
                f"Nombre corregido: {name}."
                if kept == supplier_id
                else "Ya eran el mismo proveedor: sus compras quedaron juntas."
            ),
        )
    else:
        messages.error(request, domain.message_for("invalid_supplier"))
    return redirect(f"{pages.address('entradas')}#proveedores")


@panel_admin_required
@require_POST
def compras(request):
    action = request.POST.get("action")
    if action == "supplier":
        return _correct_supplier(request, services.get_gateway())
    if action not in ("purchase", "lot", "cut", "count"):
        return HttpResponseBadRequest("Acción desconocida.")
    purchase = PurchaseForm(request.POST if action == "purchase" else None, auto_id="mercancia_%s")
    lot = LotForm(request.POST if action == "lot" else None, auto_id="pieza_%s")
    cut = CutForm(request.POST if action == "cut" else None, auto_id="despiece_%s")
    cut_outputs = CutOutputFormSet(request.POST if action == "cut" else None, prefix="salida")
    count = StockCountForm(request.POST if action == "count" else None, auto_id="conteo_%s")
    staff_ref = request.session.get(PANEL_SESSION_KEY)
    gateway = services.get_gateway()

    if action == "purchase" and purchase.is_valid():
        data = purchase.cleaned_data
        product = data["product"]
        yield_pct = data["yield_pct"]

        def register():
            # One transaction: when the store refuses the purchase, the new yield is not kept.
            with transaction.atomic():
                if yield_pct is not None:
                    ProductCost.objects.update_or_create(
                        product=product,
                        defaults={"yield_pct": yield_pct, "updated_by": staff_ref},
                    )
                gateway.register_purchase(
                    product.pk,
                    data["qty"],
                    data["total_cost"],
                    data["note"] or None,
                    staff_ref,
                    data["supplier"] or None,
                )

        detail = f" (rendimiento {yield_pct.normalize():f} %)" if yield_pct is not None else ""
        if _send(request, register, f"Entrada guardada: {product.name}{detail}."):
            return redirect(pages.address("entradas", registrar="mercancia"))
    if action == "lot" and lot.is_valid():
        data = lot.cleaned_data
        product = data["product"]
        weight = data["piece_weight_kg"]
        success = (
            f"Lote registrado: {product.name}, {data['pieces']} piezas de "
            f"{weight.normalize():f} kg. Cada pieza cuesta ${piece_price(product, weight)}."
        )
        if _send(
            request,
            lambda: gateway.register_lot(
                product.pk,
                data["pieces"],
                weight,
                data["total_cost"],
                data["note"] or None,
                staff_ref,
                data["supplier"] or None,
            ),
            success,
        ):
            return redirect(pages.address("entradas", registrar="pieza"))
    if action == "cut" and cut.is_valid() and cut_outputs.is_valid():
        data = cut.cleaned_data
        rows = [form.cleaned_data for form in cut_outputs.forms if form.cleaned_data]
        outputs = [
            {
                "product_id": row["product"].pk,
                "pieces": row["pieces"],
                "piece_weight_kg": f"{row['piece_weight_kg'].normalize():f}",
            }
            for row in rows
        ]
        names = ", ".join(f"{row['product'].name} ({row['pieces']})" for row in rows)
        success = (
            f"Despiece registrado: {data['pieces']} piezas del lote {data['source_lot']} "
            f"pasaron a {names}."
        )
        if _send(
            request,
            lambda: gateway.cut_lot(
                data["source_lot"], data["pieces"], outputs, data["note"] or None, staff_ref
            ),
            success,
        ):
            return redirect(pages.address("entradas", registrar="despiece"))
    if action == "count" and count.is_valid():
        data = count.cleaned_data
        product = data["product"]
        if _send(
            request,
            lambda: gateway.adjust_stock(
                product.pk, data["new_stock"], data["reason"].strip(), staff_ref
            ),
            f"Stock actualizado: {product.name}.",
        ):
            return redirect(pages.address("entradas", registrar="conteo"))

    key, form = {
        "purchase": ("mercancia", purchase),
        "lot": ("pieza", lot),
        "count": ("conteo", count),
        "cut": ("despiece", None),
    }[action]
    return page(request, key, form, cut=cut, cut_outputs=cut_outputs)
