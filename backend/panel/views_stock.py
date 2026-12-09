"""Stock per product in the panel (T14, S19.7, A8): list, adjust with a reason, transfer, history.

JSON for the inventory screen (the template is the frontend's; the contract is in
docs/contratos/inventario-por-fuente.md, "Stock por producto en el panel"). Every view needs a
panel admin; the writes are POST forms with CSRF (`X-CSRFToken` from a script). The rules are
`inventory.stock.plan_change` and `plan_transfer`; on PostgreSQL the SECURITY DEFINER functions
apply them. Who did it is the panel session, never a field of the form.
"""

from django.http import Http404, JsonResponse
from django.views.decorators.http import require_POST, require_safe

from inventory import stock
from inventory.models import Product
from inventory.sources import InventoryError
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import domain, services
from ventas.models import StockMovement

MOVEMENTS_DEFAULT = 50
MOVEMENTS_MAX = 200
_MESSAGES = {
    "invalid_amount": "La cantidad no es válida: números 0-9 con hasta tres decimales.",
}


def _id(value):
    text = (value or "").strip()
    return int(text) if text.isdecimal() and len(text) <= 9 else None


def _refusal(error):
    message = _MESSAGES.get(error.code) or domain.message_for(error.code)
    return JsonResponse({"code": error.code, "error": message}, status=400)


def _text(value):
    return format(value, "f")


@panel_admin_required
@require_safe
def stock_list(request):
    products = Product.objects.order_by("name").values("id", "name", "stock_unit", "stock")
    return JsonResponse(
        {
            "products": [
                {
                    "id": row["id"],
                    "name": row["name"],
                    "unit": row["stock_unit"],
                    "stock": _text(row["stock"].quantize(stock.MILLI)),
                }
                for row in products
            ]
        }
    )


def _run(request, operation, *args):
    try:
        return operation(*args, request.session.get(PANEL_SESSION_KEY)), None
    except InventoryError as error:
        if error.code == "product_not_found":
            raise Http404 from None
        return None, _refusal(error)
    except services.GatewayError as error:
        if error.code == "product_not_found":
            raise Http404 from None
        return None, _refusal(error)
    except services.GatewayUnavailable:
        return None, JsonResponse({"error": domain.UNAVAILABLE_MESSAGE}, status=503)


@panel_admin_required
@require_POST
def stock_ajustar(request):
    product_id = _id(request.POST.get("product_id"))
    if product_id is None:
        raise Http404
    outcome, refused = _run(
        request,
        stock.change_stock,
        product_id,
        request.POST.get("mode", ""),
        request.POST.get("qty", ""),
        request.POST.get("reason", ""),
    )
    if refused:
        return refused
    return JsonResponse({"product_id": product_id, "stock": _text(outcome.stocks[product_id])})


@panel_admin_required
@require_POST
def stock_traspasar(request):
    from_id, to_id = _id(request.POST.get("from_id")), _id(request.POST.get("to_id"))
    if from_id is None or to_id is None:
        raise Http404
    outcome, refused = _run(
        request,
        stock.transfer_stock,
        from_id,
        to_id,
        request.POST.get("qty", ""),
        request.POST.get("to_qty", ""),
        request.POST.get("reason", ""),
    )
    if refused:
        return refused
    return JsonResponse(
        {
            "from": {"product_id": from_id, "stock": _text(outcome.stocks[from_id])},
            "to": {"product_id": to_id, "stock": _text(outcome.stocks[to_id])},
        }
    )


@panel_admin_required
@require_safe
def stock_movimientos(request):
    limit = _id(request.GET.get("limit")) or MOVEMENTS_DEFAULT
    rows = StockMovement.objects.select_related("product").order_by("-created_at", "-pk")
    product_id = _id(request.GET.get("product_id"))
    if product_id is not None:
        rows = rows.filter(product_id=product_id)
    return JsonResponse(
        {
            "movements": [
                {
                    "id": row.pk,
                    "product_id": row.product_id,
                    "product_name": row.product.name,
                    "delta": _text(row.delta),
                    "reason": row.reason,
                    "note": row.note,
                    "staff_ref": row.staff_ref,
                    "via_product_id": row.via_product_id,
                    "created_at": row.created_at.isoformat(),
                }
                for row in rows[: min(limit, MOVEMENTS_MAX)]
            ]
        }
    )
