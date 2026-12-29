"""What the store knows about an account beyond Supabase Auth, which does the signing in."""

from django.db import models
from django.utils import timezone


class Trabajador(models.Model):
    """An account that also works in the store. The same person buys with it as anyone else."""

    account_id = models.UUIDField(unique=True, verbose_name="cuenta (id de Supabase)")
    name = models.CharField(max_length=60, blank=True, verbose_name="nombre en la tienda")
    is_active = models.BooleanField(default=True, verbose_name="activo")
    added_at = models.DateTimeField(default=timezone.now, verbose_name="agregado el")

    class Meta:
        verbose_name = "persona que trabaja en la tienda"
        verbose_name_plural = "personas que trabajan en la tienda"

    def __str__(self) -> str:
        return str(self.account_id)[:8]


class LlavesCerradas(models.Model):
    """Since when the Supabase keys of an account count: it closed its other sessions then."""

    account_id = models.UUIDField(primary_key=True, verbose_name="cuenta (id de Supabase)")
    valid_from = models.DateTimeField(verbose_name="llaves desde")

    class Meta:
        verbose_name = "cierre de las demás sesiones"
        verbose_name_plural = "cierres de las demás sesiones"

    def __str__(self) -> str:
        return str(self.account_id)[:8]
