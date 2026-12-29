"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import include, path

from config.admin_sign_in import sign_in

urlpatterns = [
    # Before the admin, whose own address of the sign-in has no limit of attempts.
    path("admin/login/", sign_in),
    path("admin/", admin.site.urls),
    # The products are a section of the panel, not a panel of their own. They are
    # mounted here and not from panel/urls.py on purpose: an include inside the
    # `panel` namespace would rename their routes to `panel:inventory:*`, and the
    # contract (docs/CONTRATO_PANEL_DJANGO.md) names them `inventory:*`.
    path("panel/productos/", include("inventory.urls")),
    # The orders board of the panel (ventas/orders_urls.py, namespace `orders`).
    path("panel/pedidos/", include("ventas.orders_urls")),
    # The customer sign-up at the counter (clientes/urls.py). /panel/clientes/ itself, the list,
    # is a page of the panel: nothing here matches it, so it goes on to panel/urls.py.
    path("panel/clientes/", include("clientes.urls")),
    # /tienda/ and /panel/ventas/...: the sales of the store (ventas/urls.py).
    # Server-side cart total and card payment (ventas/checkout_urls.py, namespace `checkout`).
    path("", include("ventas.checkout_urls")),
    path("", include("ventas.urls")),
    path("panel/", include("panel.urls")),
    path("api/v1/", include("api.urls")),
]
