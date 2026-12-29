"""`manage.py leer_tienda`: read our own public store, the one the assistant answers from."""

from django.core.management.base import BaseCommand, CommandError

from asistente.lector import ReadingFailed, leer_tienda


class Command(BaseCommand):
    help = (
        "Lee las páginas públicas de productos de nuestra tienda (STORE_ORIGIN) y guarda "
        "nombre, precio, unidad, existencia y descripción con su fecha. Si algo falla, "
        "la última lectura completa se queda como estaba."
    )

    def handle(self, *args, **options):
        try:
            reading = leer_tienda()
        except ReadingFailed as failure:
            raise CommandError(str(failure)) from None
        self.stdout.write(
            f"Leí {reading.productos.count()} productos en {reading.paginas} páginas."
        )
