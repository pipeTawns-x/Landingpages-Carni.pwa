"""Inventario (/panel/inventario/, panel:inventario): the page and the forms that move the stock.

One page with five sections (`panel.inventario`). Both forms of «Stock +» (what arrived, the right
total) answer on that row, and one of Entradas on the same form. Everything is a plain POST through
the stock service: a row lock and one ledger row per change in the same transaction, and back with
a message.
"""

from urllib.parse import urlsplit

from django.contrib import messages
from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from inventory import availability, cut, packages, stock
from inventory.models import Product
from inventory.sources import InventoryError
from panel import inventario as pages
from panel import views_compras, views_descuentos
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from panel.inventario import COUNTED, RECEIVED
from ventas import domain, services
from ventas.numeros import ungroup


def _products(request):
    """Productos: the page, or only its next rows with `?partial=1`."""
    filters = pages.product_filters(request)
    paginator = Paginator(pages.find_products(filters), pages.PRODUCTS_PAGE)
    partial = request.GET.get("partial") == "1"
    if partial:
        # A page past the end is empty, never the last page again: the script would repeat rows.
        try:
            page = paginator.page(request.GET.get("page") or 1)
        except (EmptyPage, PageNotAnInteger):
            return HttpResponse("")
    else:
        page = paginator.get_page(request.GET.get("page"))

    rows = pages.product_rows(page, pages.address(**filters, page=page.number))
    after = page.next_page_number() if page.has_next() else None
    next_link = pages.address(**filters, page=after) if after else ""
    if partial:
        response = render(request, "panel/parciales/inventario_filas.html", {"products": rows})
        if next_link:
            response.headers["X-Siguiente"] = f"{next_link}&partial=1"
        return response
    return pages.draw(
        request,
        "productos",
        products=rows,
        page_obj=page,
        next_link=next_link,
        previous_link=pages.address(**filters, page=page.previous_page_number())
        if page.has_previous()
        else "",
        filters=filters,
        level_text=pages.LEVELS[filters["estado"]][0] if filters["estado"] else "",
        categories=[
            {
                "id": one.pk,
                "name": one.name,
                "count": one.product_count,
                "url": pages.address(**(filters | {"category": one.pk})),
                "active": filters["category"] == str(one.pk),
            }
            for one in pages.categories()
        ],
        all_url=pages.address(**(filters | {"category": ""})),
        stats=pages.product_stats(),
        ledger_mismatches=pages.ledger_mismatches(),
    )


def _packages(request):
    return pages.draw(
        request, "paquetes", packages=pages.package_cards(), places=pages.landing_places()
    )


def _history(request):
    return pages.draw(request, "historial", **pages.history(request.GET))


def inventario(request):
    """The section of the address, called by `panel.views`. An unknown one is Productos."""
    section = {
        "entradas": views_compras.page,
        "paquetes": _packages,
        "descuentos": views_descuentos.page,
        "historial": _history,
    }.get(request.GET.get("seccion", ""), _products)
    return section(request)


def row_target(request, product_id):
    """Where a form of a row sends the admin back: the page that holds the row, at the row.

    `next` is only followed inside the Inventario (a path of this site that is the page itself);
    anything else, a full address included, falls back to the page without a query string.
    """
    home = reverse("panel:inventario")
    target = request.POST.get("next")
    if not target:
        return home
    parts = urlsplit(target)
    inside = not parts.scheme and not parts.netloc and parts.path == home and "\\" not in target
    return f"{target if inside else home}#p-{product_id}"


COUNT_NEEDS_REASON = "El conteo físico necesita un motivo."


def _id(value):
    return int(value) if isinstance(value, str) and value.isdecimal() else None


def _back(request, outcome, product_id=None, task=""):
    level, text = outcome
    (messages.success if level == "success" else messages.error)(request, text)
    if task:
        return redirect(pages.address("entradas", registrar=task))
    if product_id is None:
        return redirect("panel:inventario")
    # A form of a row says where it was (`next`), so the admin lands back on that row.
    return redirect(row_target(request, product_id))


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
            ungroup(request.POST.get("qty", "")),
            reason,
            done=f"Se recibió {request.POST.get('qty', '').strip()} de {product.name}.",
        ),
        product.pk,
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
        return _back(request, ("error", COUNT_NEEDS_REASON), product.pk)
    return _back(
        request,
        _apply(
            request,
            stock.change_stock,
            product.pk,
            "set",
            ungroup(request.POST.get("qty", "")),
            f"{COUNTED}: {reason}",
            done=f"Se registró el conteo de {product.name}.",
        ),
        product.pk,
    )


@panel_admin_required
@require_POST
def traspasar(request):
    """Move stock from one product to another (`to_qty` when the units differ)."""
    source = _product_or_none(request.POST.get("from_id"))
    target = _product_or_none(request.POST.get("to_id"))
    if source is None or target is None:
        return _back(
            request, ("error", domain.ERROR_MESSAGES["product_not_found"]), task="traspaso"
        )
    return _back(
        request,
        _apply(
            request,
            stock.transfer_stock,
            source.pk,
            target.pk,
            ungroup(request.POST.get("qty", "")),
            ungroup(request.POST.get("to_qty", "")),
            request.POST.get("reason", ""),
            done=f"Se traspasó de {source.name} a {target.name}.",
        ),
        task="traspaso",
    )


@panel_admin_required
@require_POST
def disponibilidad(request):
    """ "Sin stock hasta nuevo aviso" or "disponible a partir de HH:MM" (Mexico City)."""
    product = _product_or_none(request.POST.get("product_id"), Product.objects)
    if product is None:
        return _back(
            request, ("error", domain.ERROR_MESSAGES["product_not_found"]), task="disponibilidad"
        )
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
        task="disponibilidad",
    )


@panel_admin_required
@require_POST
def despiece(request):
    """Cut one product into others: the source goes down, each output up, with the note."""
    source = _product_or_none(request.POST.get("source_id"))
    if source is None:
        return _back(
            request, ("error", domain.ERROR_MESSAGES["product_not_found"]), task="despiece"
        )
    rows = list(
        zip(request.POST.getlist("output_id"), request.POST.getlist("output_qty"), strict=False)
    )
    # The form draws three rows with no script: an unused row posts "" and "" and is skipped.
    rows = [(i, q) for i, q in rows if i.strip() or q.strip()]
    ids, quantities = [i for i, _ in rows], [ungroup(q) for _, q in rows]
    if not ids or not all(_id(i) for i in ids):
        return _back(request, ("error", domain.ERROR_MESSAGES["invalid_amount"]), task="despiece")
    return _back(
        request,
        _apply(
            request,
            lambda qty, outputs, note, staff: cut.cut_product(source.pk, qty, outputs, note, staff),
            ungroup(request.POST.get("source_qty", "")),
            list(zip((_id(i) for i in ids), quantities, strict=True)),
            request.POST.get("note", ""),
            done=f"Se registró el despiece de {source.name}.",
        ),
        task="despiece",
    )
