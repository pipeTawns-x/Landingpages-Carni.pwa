"""Order: a paid counter ticket, linked to the real order in Supabase.

The real order is born and changes in Postgres (the `panel_orders` view reads it; see
`ventas.models.PanelOrder`), so Supabase stays the source of truth. Django keeps the link to it
and a snapshot of the total, and nothing else: no copy of the lines, the customer or the status.
"""

from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q


class Order(models.Model):
    # One paid ticket makes exactly one order. A ticket that was charged cannot be deleted: with
    # CASCADE its order would go with it, and a sale is history that has to stay.
    cart = models.OneToOneField("cart.Cart", on_delete=models.PROTECT, verbose_name="ticket")
    # A snapshot of what the store charged, in pesos: the server's number, never a typed one.
    total = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
        verbose_name="total",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="creada el")
    # The id of the real order (`orders.id` in Supabase). No foreign key on purpose: that table is
    # not Django's. Unique, so a real order is claimed once; empty until the ticket is linked.
    supabase_order_id = models.UUIDField(
        unique=True, null=True, blank=True, verbose_name="folio de Supabase"
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "orden"
        verbose_name_plural = "órdenes"
        constraints = [
            CheckConstraint(
                condition=Q(total__gte=0), name="order_manager_order_total_not_negative"
            ),
        ]

    def __str__(self) -> str:
        return f"orden {self.pk}"
