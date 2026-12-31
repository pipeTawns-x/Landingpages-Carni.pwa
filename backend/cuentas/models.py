"""What the store knows about an account beyond Supabase Auth, which does the signing in."""

from django.db import models
from django.utils import timezone


class Trabajador(models.Model):
    """An account that also works in the store. The same person buys with it as anyone else."""

    account_id = models.UUIDField(unique=True, verbose_name="cuenta (id de Supabase)")
    name = models.CharField(max_length=60, blank=True, verbose_name="nombre en la tienda")
    is_active = models.BooleanField(default=True, verbose_name="activo")
    added_at = models.DateTimeField(default=timezone.now, verbose_name="agregado el")
    # Everybody prepares orders. Whoever the owner switches on delivers them instead, until she
    # switches it off: it does not end with the day.
    delivers = models.BooleanField(default=False, verbose_name="reparte")
    delivers_since = models.DateTimeField(null=True, blank=True, verbose_name="reparte desde")
    # Their board says they are here every time it asks (`cuentas.turnos`).
    connected_at = models.DateTimeField(null=True, blank=True, verbose_name="se conectó el")
    seen_at = models.DateTimeField(null=True, blank=True, verbose_name="visto el")

    class Meta:
        verbose_name = "persona que trabaja en la tienda"
        verbose_name_plural = "personas que trabajan en la tienda"

    def __str__(self) -> str:
        return str(self.account_id)[:8]

    @property
    def role(self) -> str:
        """What they do today, in the words of the API: one board or the other."""
        return "repartidor" if self.delivers else "carnicero"


class ModoDeAsignacion(models.Model):
    """How the paid orders reach who prepares them (`cuentas.turnos`). One row, chosen by the
    owner in Trabajadores; without it, the store deals them out."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1)
    automatic = models.BooleanField(default=True, verbose_name="automático")
    changed_at = models.DateTimeField(auto_now=True, verbose_name="cambiado el")
    changed_by = models.CharField(max_length=100, blank=True, verbose_name="quién lo cambió")

    class Meta:
        verbose_name = "modo de asignación"
        verbose_name_plural = "modo de asignación"
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="cuentas_un_modo_de_asignacion")
        ]

    def __str__(self) -> str:
        return "automático" if self.automatic else "cada quien toma"


class LlavesCerradas(models.Model):
    """Since when the Supabase keys of an account count: it closed its other sessions then."""

    account_id = models.UUIDField(primary_key=True, verbose_name="cuenta (id de Supabase)")
    valid_from = models.DateTimeField(verbose_name="llaves desde")

    class Meta:
        verbose_name = "cierre de las demás sesiones"
        verbose_name_plural = "cierres de las demás sesiones"

    def __str__(self) -> str:
        return str(self.account_id)[:8]


class FotoDeCuenta(models.Model):
    """The photo an account chose for itself, already small. Only its owner gets it back."""

    account_id = models.UUIDField(primary_key=True, verbose_name="cuenta (id de Supabase)")
    image = models.BinaryField(verbose_name="imagen")
    content_type = models.CharField(max_length=20, verbose_name="tipo de imagen")
    updated_at = models.DateTimeField(default=timezone.now, verbose_name="cambiada el")

    class Meta:
        verbose_name = "foto de una cuenta"
        verbose_name_plural = "fotos de las cuentas"

    def __str__(self) -> str:
        return str(self.account_id)[:8]


class CuentaBloqueada(models.Model):
    """An account the owner does not let in. Lifting it keeps the row: who, when and why stay."""

    account_id = models.UUIDField(primary_key=True, verbose_name="cuenta (id de Supabase)")
    reason = models.CharField(max_length=200, verbose_name="motivo")
    blocked_at = models.DateTimeField(default=timezone.now, verbose_name="bloqueada el")
    blocked_by = models.CharField(max_length=100, verbose_name="quién la bloqueó")
    lifted_at = models.DateTimeField(null=True, blank=True, verbose_name="levantado el")

    class Meta:
        verbose_name = "cuenta bloqueada"
        verbose_name_plural = "cuentas bloqueadas"

    def __str__(self) -> str:
        return str(self.account_id)[:8]
