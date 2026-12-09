"""The routes of the server-side total and the card payment, under the `checkout` namespace.

Mounted from `config/urls.py` with `path("", include("ventas.checkout_urls"))`.
"""

from django.urls import path

from ventas.views import carrito, pagos

app_name = "checkout"

urlpatterns = [
    path("carrito/total/", carrito.total, name="carrito_total"),
    path("pagos/checkout/", pagos.checkout, name="pagos_checkout"),
    path("pagos/stripe/webhook/", pagos.stripe_webhook, name="stripe_webhook"),
]
