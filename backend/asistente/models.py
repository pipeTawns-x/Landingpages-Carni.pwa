"""The models of the store assistant: the reading of our pages, the chat of each account and
the alerts of the risk rules.

Django manages these tables, so they live in the `django` schema, which the public API of the
database does not expose.
"""

import datetime

from django.db import models
from django.db.models import Q
from django.utils import timezone


class Lectura(models.Model):
    """One reading of the store by `manage.py leer_tienda`.

    Only a `BUENA` one has products. A reading that stops half way stays as `FALLIDA` with the
    reason, and the last good one keeps answering. One reading runs at a time: the database
    refuses a second row `EN_CURSO`.
    """

    class Estado(models.TextChoices):
        EN_CURSO = "en_curso", "En curso"
        BUENA = "buena", "Completa"
        FALLIDA = "fallida", "Falló"

    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.EN_CURSO)
    iniciada = models.DateTimeField(default=timezone.now)
    terminada = models.DateTimeField(null=True, blank=True)
    paginas = models.PositiveSmallIntegerField("páginas leídas", default=0)
    error = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-iniciada", "-pk"]
        verbose_name = "lectura de la tienda"
        verbose_name_plural = "lecturas de la tienda"
        constraints = [
            models.UniqueConstraint(
                fields=["estado"],
                condition=Q(estado="en_curso"),
                name="asistente_una_lectura_a_la_vez",
            )
        ]

    def __str__(self) -> str:
        return f"Lectura del {timezone.localtime(self.iniciada):%d/%m/%Y %H:%M}"

    @classmethod
    def ultima_buena(cls):
        """The newest complete reading, or None."""
        return cls.objects.filter(estado=cls.Estado.BUENA).order_by("-iniciada", "-pk").first()


class ProductoLeido(models.Model):
    """One product as its public page said it at the time of the reading."""

    lectura = models.ForeignKey(Lectura, on_delete=models.CASCADE, related_name="productos")
    producto_id = models.PositiveBigIntegerField()
    nombre = models.CharField(max_length=200)
    precio = models.DecimalField(max_digits=10, decimal_places=2)
    unidad = models.CharField(max_length=20)
    existencia = models.CharField(max_length=80, blank=True)
    descripcion = models.TextField("descripción", blank=True)
    direccion = models.CharField("dirección", max_length=200)

    class Meta:
        ordering = ["nombre", "pk"]
        verbose_name = "producto leído"
        verbose_name_plural = "productos leídos"

    def __str__(self) -> str:
        return self.nombre


class Mensaje(models.Model):
    """One line of the chat of an account. A visitor's chat is never stored.

    `al_modelo` is False for what must not be sent to the model again: a message the rules
    stopped, and the answers about purchases.
    """

    class Rol(models.TextChoices):
        PERSONA = "persona", "Persona"
        ASISTENTE = "asistente", "Asistente"

    cuenta = models.UUIDField(db_index=True)
    rol = models.CharField(max_length=10, choices=Rol.choices)
    texto = models.TextField()
    productos = models.JSONField(default=list, blank=True)
    al_modelo = models.BooleanField(default=True)
    creado = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["pk"]
        verbose_name = "mensaje del chat"
        verbose_name_plural = "mensajes del chat"

    def __str__(self) -> str:
        return f"{self.get_rol_display()} ({timezone.localtime(self.creado):%d/%m/%Y %H:%M})"


ALERT_LIFETIME = datetime.timedelta(days=30)


def _expiry():
    return timezone.now() + ALERT_LIFETIME


class Alerta(models.Model):
    """A risk the rules saw in a message: when, what kind, who and a masked piece. It expires.

    Who is the account of the session, or for a visitor a short mark of the day
    (`asistente.visita`); an address is never kept.
    """

    class Tipo(models.TextChoices):
        TARJETA = "tarjeta", "Datos de tarjeta"
        CONTRASENA = "contrasena", "Contraseña"
        REGLAS = "reglas", "Intento de cambiar las reglas del asistente"
        DATOS_AJENOS = "datos_ajenos", "Datos de otra persona"
        PRECIO = "precio", "Intento de cambiar un precio"

    # Kinds that may well be a slip of an honest person, not an attempt.
    DESCUIDOS = (Tipo.TARJETA, Tipo.CONTRASENA)

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    cuenta = models.UUIDField(null=True, blank=True, db_index=True)
    huella = models.CharField("huella de visita", max_length=8, blank=True)
    fragmento = models.CharField("pedazo tapado", max_length=120)
    creada = models.DateTimeField(default=timezone.now)
    caduca = models.DateTimeField(default=_expiry)
    revisada = models.DateTimeField(null=True, blank=True)
    revisada_por = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["-creada", "-pk"]
        verbose_name = "alerta del chat"
        verbose_name_plural = "alertas del chat"

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} ({timezone.localtime(self.creada):%d/%m/%Y})"

    @property
    def es_descuido(self):
        return self.tipo in self.DESCUIDOS

    @classmethod
    def vigentes(cls):
        """The alerts that have not expired."""
        return cls.objects.filter(caduca__gt=timezone.now())

    @classmethod
    def soltar_vencidas(cls):
        """Drop the ones that expired: nobody promised to keep them longer."""
        cls.objects.filter(caduca__lte=timezone.now()).delete()

    @classmethod
    def anotar(cls, tipo, fragmento, cuenta=None, huella=""):
        """Keep a new alert and drop the ones that expired."""
        cls.soltar_vencidas()
        created = timezone.now()
        return cls.objects.create(
            tipo=tipo,
            fragmento=fragmento[:120],
            cuenta=cuenta,
            huella="" if cuenta else huella,
            creada=created,
            caduca=created + ALERT_LIFETIME,
        )


class VisitaCerrada(models.Model):
    """A visitor who may not use the chat today, by their mark of the day (`asistente.visita`).

    The mark changes every day, so it never lasts more than the day it was written for.
    """

    huella = models.CharField("huella de visita", max_length=8)
    dia = models.DateField("día")
    cerrada = models.DateTimeField(default=timezone.now)
    cerrada_por = models.CharField(max_length=100, blank=True)

    class Meta:
        verbose_name = "visita sin chat"
        verbose_name_plural = "visitas sin chat"
        constraints = [
            models.UniqueConstraint(fields=["huella", "dia"], name="asistente_visita_y_dia")
        ]

    def __str__(self) -> str:
        return f"{self.huella} ({self.dia:%d/%m/%Y})"
