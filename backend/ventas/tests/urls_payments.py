"""The project's routes plus the checkout routes, for the tests of the cart total and the payment.

`config/urls.py` belongs to the orchestrator; until it mounts `ventas.checkout_urls`, the tests
mount it here so they exercise the real middleware (CSRF included) and the real views.
"""

from django.urls import include, path

from config.urls import urlpatterns as project_patterns

urlpatterns = [path("", include("ventas.checkout_urls")), *project_patterns]
