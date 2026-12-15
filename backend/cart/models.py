"""The ticket of a sale at the counter: a `Cart(user, products)` on the real store.

Supabase stays the source of truth for orders and products. What Django keeps is the ticket of each
sale that was charged: who charged it, which products it took and how much of each. One order
(`order_manager.Order`) belongs to it, with the folio of the real one. Its tables live in the
`django` schema (`search_path=django,public`) and none of them takes a database constraint on a
table that belongs to Supabase.

Not to be confused with `ventas.cart`, the cart of the sale in progress: that one lives in the
session of the cashier and is emptied when the sale is charged.
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q, UniqueConstraint


class SaleMode(models.TextChoices):
    """How a product was asked for at the counter: the three modes `ventas.domain` already names."""

    MONEY = "money", "Por dinero"
    WEIGHT = "weight", "Por peso"
    PIECES = "pieces", "Por piezas"


class Cart(models.Model):
    """The ticket of a sale at the counter.

    `user` is the cashier: a Django user that the Supabase handoff created (`panel/access.py`),
    never a customer. `products` is a many-to-many, but through `CartItem`, so each
    product carries its quantity and sale mode.
    """

    # A ticket is the evidence of a sale: its cashier is deactivated, never deleted from under it.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, verbose_name="cajero"
    )
    products = models.ManyToManyField(
        "product.Product", through="CartItem", verbose_name="productos"
    )

    class Meta:
        verbose_name = "ticket"
        verbose_name_plural = "tickets"

    def __str__(self) -> str:
        return f"ticket {self.pk}"


class CartItem(models.Model):
    """One line of a ticket: a product, how much of it and how it was asked for."""

    SaleMode = SaleMode

    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, verbose_name="ticket")
    # `products` belongs to Supabase, so the relation lives in Django only (`db_constraint=False`,
    # as in `inventory.CutSpec`). Deleting a product does not touch the tickets that sold it.
    product = models.ForeignKey(
        "product.Product",
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        verbose_name="producto",
    )
    quantity = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
        verbose_name="cantidad",
        help_text=(
            "Kilos, o piezas cuando la venta es por piezas. En una venta por dinero son los "
            "kilos que alcanzó ese monto, según la cotización de la tienda."
        ),
    )
    sale_mode = models.CharField(
        max_length=10,
        choices=SaleMode.choices,
        default=SaleMode.WEIGHT,
        verbose_name="forma de venta",
    )

    class Meta:
        ordering = ["id"]
        verbose_name = "línea del ticket"
        verbose_name_plural = "líneas del ticket"
        constraints = [
            UniqueConstraint(fields=["cart", "product"], name="cart_cartitem_one_line_per_product"),
            CheckConstraint(condition=Q(quantity__gt=0), name="cart_cartitem_quantity_positive"),
            CheckConstraint(
                condition=Q(sale_mode__in=SaleMode.values), name="cart_cartitem_sale_mode_known"
            ),
        ]

    def __str__(self) -> str:
        return f"línea {self.pk} del ticket {self.cart_id}"
