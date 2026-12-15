"""The customers registered at the counter.

Django keeps who the customer is and when they accepted the privacy notice, nothing else: no
password and no user. The store account of a customer lives in Supabase, and the cashier only
sends the invitation to create it.
"""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

WHATSAPP_DIGITS = 10
WHATSAPP_PATTERN = r"^[0-9]{10}$"


class Cliente(models.Model):
    nombre = models.CharField("nombre", max_length=120)
    # Ten digits, no prefix: the invitation view adds the country code (52) for `wa.me`.
    whatsapp = models.CharField(
        "WhatsApp",
        max_length=WHATSAPP_DIGITS,
        unique=True,
        validators=[RegexValidator(WHATSAPP_PATTERN, "Escribe el WhatsApp a 10 dígitos.")],
        error_messages={"unique": "Ese WhatsApp ya está registrado."},
    )
    aviso_aceptado_el = models.DateTimeField("aviso de privacidad aceptado el")
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="clientes_registrados",
        verbose_name="registrado por",
    )
    creado_el = models.DateTimeField("creado el", auto_now_add=True)

    class Meta:
        ordering = ["-creado_el", "-pk"]
        verbose_name = "cliente"
        verbose_name_plural = "clientes"
        constraints = [
            models.CheckConstraint(
                condition=Q(whatsapp__regex=WHATSAPP_PATTERN),
                name="cliente_whatsapp_10_digitos",
            ),
        ]

    def __str__(self):
        # Neither the name nor the phone: this text ends up in logs and in the admin breadcrumbs.
        return f"Cliente #{self.pk}"
