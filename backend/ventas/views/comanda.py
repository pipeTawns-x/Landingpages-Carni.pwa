"""The comanda of an order (/panel/pedidos/<uuid>/comanda/): the sheet the cutting table works from.

It loads the order the way the order detail page does (`PanelOrder` and `with_labels`), so the lines
are read once, from the same JSON, and never parsed here. A package says what to cut for it, for all
the packages of the line (`with_contents`). It only reads: the status of the order
changes from the board. The sheet leaves out the phone and the address on purpose: the cutting
table needs what to cut and for whom, and a sheet of paper is easy to leave lying around.
"""

from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_safe

from panel.access import panel_admin_required
from ventas.models import PanelOrder
from ventas.views.comun import with_contents, with_labels


@panel_admin_required
@require_safe
def comanda(request, pk):
    order = with_contents(with_labels(get_object_or_404(PanelOrder, pk=pk)))
    return render(request, "ventas/comanda/comanda.html", {"order": order})
