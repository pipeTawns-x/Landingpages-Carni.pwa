"""The cash close of the panel: count what there is, keep it, and look at one already made.

Only the administration opens it, from «Nueva venta». What each sale is worth is read from the
store when the close is kept (`ventas.corte`); the page only sends what was counted by hand.
"""

import csv

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST, require_safe

from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import corte as closes
from ventas import hoja
from ventas.forms import CloseForm
from ventas.models import CashClose

# Two weeks: enough to see every day of the week twice. From there each one leads to the one before.
HISTORY = 14
CHANGED = (
    "Ese corte de caja ya estaba hecho, o una venta cambió mientras contabas. "
    "Estos son los números de ahora."
)


def _sold(movements):
    """What the sales of a close say, the same for the one that is open and for one already made."""
    return {
        "entries": closes.with_their_orders(movements),
        "people": closes.by_person(movements),
        "ways": closes.by_way(movements),
    }


def _page(request, opened, form):
    usual = closes.usual_of(timezone.now())
    context = {
        "opened": opened,
        "form": form,
        "last": closes.last_close(),
        "usual": usual,
        "reached": round(opened.total * 100 / usual) if usual else None,
        "history": closes.history(HISTORY),
        **_sold(opened.movements),
    }
    return render(request, "ventas/corte.html", context, status=400 if form.is_bound else 200)


@panel_admin_required
@require_safe
def corte(request):
    opened = closes.open_close()
    return _page(request, opened, CloseForm(opened=opened))


@panel_admin_required
@require_POST
def corte_cerrar(request):
    opened = closes.open_close()
    form = CloseForm(request.POST, opened=opened)
    if not form.is_valid():
        return _page(request, opened, form)
    try:
        done = closes.close(
            **form.cleaned_data["close"],
            by=request.session.get(PANEL_SESSION_KEY, ""),
            by_name=request.user.get_full_name().strip(),
        )
    except closes.CloseChangedError:
        messages.warning(request, CHANGED)
        return redirect("ventas:corte")
    messages.success(request, f"Corte de caja {done.number} guardado.")
    return redirect("ventas:corte_hecho", done.number)


@panel_admin_required
@require_safe
def corte_excel(request):
    """Every close in one sheet, to send to whoever keeps the accounts."""
    name = f"cortes-de-caja-{timezone.localdate():%Y-%m-%d}.csv"
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    # Excel reads the accents right only when the file starts by saying it is UTF-8.
    response.write("\ufeff")
    csv.writer(response).writerows(hoja.rows())
    return response


@panel_admin_required
@require_safe
def corte_hecho(request, number):
    done = get_object_or_404(CashClose.objects.prefetch_related("counts"), number=number)
    movements = list(done.movements.all())
    sold = sum((one.amount_mxn for one in movements), closes.ZERO)
    usual = closes.usual_of(done.until, before=done.number)
    context = {
        "close": done,
        "sold": sold,
        "usual": usual,
        "compared": closes.compared(sold, usual),
        "newer": closes.last_close().number > done.number,
        **_sold(movements),
        "online": closes.Online(done.online_sales, done.online_amount),
    }
    return render(request, "ventas/corte_hecho.html", context)
