"""Cut by product (despiece): 3 pollos → pechugas, piernas y alitas (20261128000008).

`cut_product_stock` takes `source_qty` from the source (in its unit) and adds each output's qty,
with one 'cut' movement each (the outputs carry `via_product_id` = the source) and the note.
In production the `django` role cannot write the ledger: the SECURITY DEFINER function does it.
On SQLite (tests and the preview) the same rules run over the ORM, with the rows locked by
ascending id, as `inventory.stock` does. Lot cuts stay with `cut_lot` (Compras).
"""

from decimal import Decimal

from django.db import connection, transaction

from inventory.pricing import MILLI
from inventory.sources import InventoryError
from inventory.stock import parse_quantity

MAX_OUTPUTS = 20


def _whole(product, qty):
    if product.stock_unit == "piece" and qty != qty.to_integral_value():
        raise InventoryError("invalid_amount", f"{product.name} is counted in whole pieces")


def cut_product(source_id, source_qty, outputs, note, staff_ref):
    """`outputs` is [(product_id, qty)]. Returns {product_id: new stock}."""
    note = (note or "").strip()
    if not note or len(note) > 200:
        raise InventoryError("reason_required", "the cut needs its note")
    who = (staff_ref or "").strip()
    if not who or len(who) > 100:
        raise InventoryError("invalid_staff_ref", "who did it, at most 100 characters")
    taken = parse_quantity(source_qty)
    pairs = [(int(pid), parse_quantity(qty)) for pid, qty in outputs]
    ids = [pid for pid, _ in pairs]
    if taken <= 0 or not pairs or len(pairs) > MAX_OUTPUTS or len(set(ids)) != len(ids):
        raise InventoryError("invalid_amount", "a source quantity and distinct outputs")
    if any(qty <= 0 for _, qty in pairs):
        raise InventoryError("invalid_amount", "each output above zero")
    if source_id in ids:
        raise InventoryError("same_product", "the source cannot be one of its outputs")
    if connection.vendor == "postgresql":
        from ventas import services

        result = services.get_gateway().cut_product_stock(
            source_id,
            taken,
            [{"product_id": pid, "qty": format(qty, "f")} for pid, qty in pairs],
            note,
            who,
        )
        stocks = {source_id: Decimal(result["source_stock"])}
        stocks.update({o["product_id"]: Decimal(o["stock"]) for o in result["outputs"]})
        return stocks
    return _cut_on_the_orm(source_id, taken, pairs, note, who)


def _cut_on_the_orm(source_id, taken, pairs, note, who):
    from inventory.models import Product
    from ventas.models import StockMovement

    with transaction.atomic():
        all_ids = sorted({source_id, *(pid for pid, _ in pairs)})
        rows = {p.pk: p for p in Product.objects.select_for_update().filter(pk__in=all_ids)}
        if len(rows) != len(all_ids):
            raise InventoryError("product_not_found", "a product of the cut does not exist")
        source = rows[source_id]
        _whole(source, taken)
        for pid, qty in pairs:
            _whole(rows[pid], qty)
        if taken > source.stock:
            raise InventoryError(
                "insufficient_stock", f"{source.name} has {source.stock}, cannot cut {taken}"
            )
        stocks = {source_id: (source.stock - taken).quantize(MILLI)}
        Product.objects.filter(pk=source_id).update(stock=stocks[source_id])
        movements = [
            StockMovement(
                product_id=source_id, delta=-taken, reason="cut", note=note, staff_ref=who
            )
        ]
        for pid, qty in pairs:
            stocks[pid] = (rows[pid].stock + qty).quantize(MILLI)
            Product.objects.filter(pk=pid).update(stock=stocks[pid], track_stock=True)
            movements.append(
                StockMovement(
                    product_id=pid,
                    delta=qty,
                    reason="cut",
                    note=note,
                    staff_ref=who,
                    via_product_id=source_id,
                )
            )
        StockMovement.objects.bulk_create(movements)
    return stocks
