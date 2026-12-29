"""BillingProfile: a user and the Address that user invoices to.

It holds just those two fields, one profile for each user: the address its
invoices would carry (the CFDI itself is still to be decided). Both ends live
in Django's own schema, so both keep their database foreign key.
"""

from django.conf import settings
from django.db import models


class BillingProfile(models.Model):
    # A profile means nothing without its user, so it goes with them.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name="usuario"
    )
    # Fiscal data: an address that a profile still uses is never deleted from under it.
    address = models.ForeignKey(
        "address.Address", on_delete=models.PROTECT, verbose_name="dirección"
    )

    class Meta:
        verbose_name = "perfil de facturación"
        verbose_name_plural = "perfiles de facturación"
        constraints = [
            models.UniqueConstraint(fields=["user"], name="billing_one_per_user"),
        ]

    def __str__(self) -> str:
        return f"perfil de facturación {self.pk}"
