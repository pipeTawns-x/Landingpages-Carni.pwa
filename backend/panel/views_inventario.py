"""The Inventario page of the panel: the real stock, its ledger and the history (rule 4).

Eduardo's rule 4: `products.stock` is the sum of `stock_movements`; the panel says so, and names
the products where it does not add up. The forms of the page (recibir, conteo, traspaso,
despiece, disponibilidad) post to their own views as they are wired.
"""

from decimal import Decimal

from django.contrib import messages
from django.db.models import Sum
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from inventory import availability, cut, packages, stock
from inventory.models import Product
from inventory.sources import InventoryError
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from panel.metrics import LOW_STOCK_THRESHOLD
from ventas import domain, services
from ventas.models import StockMovement

HISTORY = 50
ZERO = Decimal("0")


def _stock(product):
    """Pieces are whole numbers (rule 5); kilos keep their three decimals."""
    if product.stock_unit == "piece":
        return int(product.stock)
    return product.stock


def _products(products):
    return [
        {
            "id": product.id,
            "name": product.name,
            "unit": "piece" if product.stock_unit == "piece" else "kg",
            "stock": _stock(product),
            "availability": product.availability,
            "available_from": None
            if product.available_from is None
            else timezone.localtime(product.available_from).time(),
            # The same rule as "Stock bajo" on the home of the panel (panel.metrics.low_stock).
            "is_low": product.stock <= LOW_STOCK_THRESHOLD,
        }
        for product in products
    ]


def _movements():
    rows = StockMovement.objects.select_related("product", "via_product").order_by(
        "-created_at", "-id"
    )[:HISTORY]
    return [
        {
            "product_name": row.product.name,
            "delta": row.delta,
            "reason": row.reason,
            "note": row.note,
            "staff_ref": row.staff_ref,
            "created_at": row.created_at,
            "via_product_name": row.via_product.name if row.via_product_id else None,
        }
        for row in rows
    ]


def _ledger_mismatches(products):
    sums = dict(
        StockMovement.objects.values("product_id")
        .annotate(total=Sum("delta"))
        .values_list("product_id", "total")
    )
    return [
        {"name": product.name, "stock": product.stock, "ledger_sum": sums.get(product.id, ZERO)}
        for product in products
        if product.stock != sums.get(product.id, ZERO)
    ]


def inventario(request):
    """Draw the page. Called by `panel.views.inventario`, which guards it."""
    products = list(Product.objects.select_related("package").order_by("name"))
    mismatches = _ledger_mismatches(products)
    context = {
        # What is received, counted and moved; a package only has the stock of its cuts.
        "products": _products([one for one in products if not packages.is_package(one)]),
        # What the customer sees as available or not: a package can be paused like the rest.
        "sellable": [{"id": one.id, "name": one.name} for one in products],
        "movements": _movements(),
        "ledger_ok": not mismatches,
        "ledger_mismatches": mismatches,
        # A cut by product (3 chickens -> breasts, legs, wings) has no mapping yet; the lot cut
        # lives in Compras (`cut_lot`).
        "cut_sources": [],
    }
    return render(request, "panel/inventario.html", context)


# The forms of the page: plain POST, through the stock service (row lock and one ledger row per
# change in the same transaction), and back to the page with a message.
RECEIVED = "Recibí"
COUNTED = "Conteo físico"
COUNT_NEEDS_REASON = "El conteo físico necesita un motivo."


def _id(value):
    return int(value) if isinstance(value, str) and value.isdecimal() else None


def _back(request, outcome):
    level, text = outcome
    (messages.success if level == "success" else messages.error)(request, text)
    return redirect("panel:inventario")


def _apply(request, operation, *args, done):
    """Run one stock operation; say what happened in words."""
    try:
        operation(*args, request.session.get(PANEL_SESSION_KEY))
    except (InventoryError, services.GatewayError) as error:
        return "error", domain.message_for(error.code)
    except services.GatewayUnavailable:
        return "error", domain.UNAVAILABLE_MESSAGE
    return "success", done


def _product_or_none(value, products=None):
    """The product a form names, among those with a stock of their own unless told otherwise."""
    product_id = _id(value)
    products = packages.stocked() if products is None else products
    return None if product_id is None else products.filter(pk=product_id).first()


@panel_admin_required
@require_POST
def recibir(request):
    """ "Recibí", the main action: the admin writes what arrived (4), not the total (rule 4)."""
    product = _product_or_none(request.POST.get("product_id"))
    if product is None:
        return _back(request, ("error", domain.ERROR_MESSAGES["product_not_found"]))
    note = request.POST.get("note", "").strip()
    reason = f"{RECEIVED}: {note}" if note else RECEIVED
    return _back(
        request,
        _apply(
            request,
            stock.change_stock,
            product.pk,
            "add",
            request.POST.get("qty", ""),
            reason,
            done=f"Se recibió {request.POST.get('qty', '').strip()} de {product.name}.",
        ),
    )


@panel_admin_required
@require_POST
def conteo(request):
    """A physical count sets the stock; it always carries its reason (rule 4)."""
    product = _product_or_none(request.POST.get("product_id"))
    if product is None:
        return _back(request, ("error", domain.ERROR_MESSAGES["product_not_found"]))
    reason = request.POST.get("reason", "").strip()
    if not reason:
        return _back(request, ("error", COUNT_NEEDS_REASON))
    return _back(
        request,
        _apply(
            request,
            stock.change_stock,
            product.pk,
            "set",
            request.POST.get("qty", ""),
            f"{COUNTED}: {reason}",
            done=f"Se registró el conteo de {product.name}.",
        ),
    )


@panel_admin_required
@require_POST
def traspasar(request):
    """Move stock from one product to another (`to_qty` when the units differ)."""
    source = _product_or_none(request.POST.get("from_id"))
    target = _product_or_none(request.POST.get("to_id"))
    if source is None or target is None:
        return _back(request, ("error", domain.ERROR_MESSAGES["product_not_found"]))
    return _back(
        request,
        _apply(
            request,
            stock.transfer_stock,
            source.pk,
            target.pk,
            request.POST.get("qty", ""),
            request.POST.get("to_qty", ""),
            request.POST.get("reason", ""),
            done=f"Se traspasó de {source.name} a {target.name}.",
        ),
    )


@panel_admin_required
@require_POST
def disponibilidad(request):
    """ "Sin stock hasta nuevo aviso" or "disponible a partir de HH:MM" (Mexico City)."""
    product = _product_or_none(request.POST.get("product_id"), Product.objects)
    if product is None:
        return _back(request, ("error", domain.ERROR_MESSAGES["product_not_found"]))
    return _back(
        request,
        _apply(
            request,
            lambda state, hhmm, staff: availability.set_availability(
                product.pk, state, hhmm, staff
            ),
            request.POST.get("availability", ""),
            request.POST.get("available_from", ""),
            done=f"Se actualizó la disponibilidad de {product.name}.",
        ),
    )


@panel_admin_required
@require_POST
def despiece(request):
    """Cut one product into others: the source goes down, each output up, with the note."""
    source = _product_or_none(request.POST.get("source_id"))
    if source is None:
        return _back(request, ("error", domain.ERROR_MESSAGES["product_not_found"]))
    rows = list(
        zip(request.POST.getlist("output_id"), request.POST.getlist("output_qty"), strict=False)
    )
    # The form draws three rows with no script: an unused row posts "" and "" and is skipped.
    rows = [(i, q) for i, q in rows if i.strip() or q.strip()]
    ids, quantities = [i for i, _ in rows], [q for _, q in rows]
    if not ids or not all(_id(i) for i in ids):
        return _back(request, ("error", domain.ERROR_MESSAGES["invalid_amount"]))
    return _back(
        request,
        _apply(
            request,
            lambda qty, outputs, note, staff: cut.cut_product(source.pk, qty, outputs, note, staff),
            request.POST.get("source_qty", ""),
            list(zip((_id(i) for i in ids), quantities, strict=True)),
            request.POST.get("note", ""),
            done=f"Se registró el despiece de {source.name}.",
        ),
    )
