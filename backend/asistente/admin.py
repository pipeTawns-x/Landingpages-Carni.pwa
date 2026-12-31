"""The blue admin of the assistant, for the developer: everything is read-only."""

from django.contrib import admin
from django.utils import timezone

from asistente.models import Alerta, Lectura, ProductoLeido, VisitaCerrada


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Alerta)
class AlertaAdmin(ReadOnlyAdmin):
    list_display = ("creada", "tipo", "fragmento", "cuenta", "huella", "revisada", "caduca")
    list_filter = ("tipo", "creada", "revisada")
    search_fields = ("fragmento", "huella")

    def get_queryset(self, request):
        return super().get_queryset(request).filter(caduca__gt=timezone.now())


@admin.register(VisitaCerrada)
class VisitaCerradaAdmin(ReadOnlyAdmin):
    list_display = ("huella", "dia", "cerrada", "cerrada_por")
    list_filter = ("dia",)


@admin.register(Lectura)
class LecturaAdmin(ReadOnlyAdmin):
    list_display = ("iniciada", "estado", "paginas", "terminada", "error")
    list_filter = ("estado", "iniciada")


@admin.register(ProductoLeido)
class ProductoLeidoAdmin(ReadOnlyAdmin):
    list_display = ("nombre", "precio", "unidad", "existencia", "lectura")
    list_filter = ("unidad", "lectura")
    list_select_related = ("lectura",)
    search_fields = ("nombre",)
