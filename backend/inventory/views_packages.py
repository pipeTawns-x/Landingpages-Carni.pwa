"""«Armar paquete»: the panel page that builds a package and edits it.

The form is Django's and posts normally; its contents are a React island (src/paquetes) that keeps
the hidden field `lineas`. The rules are `inventory.packages`; this module turns them into a page.
The money the island shows is only a guide: the server keeps the price she wrote.
"""

import json
import logging

from django.contrib import messages
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render

from inventory import packages, services
from inventory.forms import PackageForm
from inventory.models import Product
from inventory.views import _photo_upload, landing_block, resend_fields, save_landing
from panel.access import panel_admin_required
from panel.inventario import address
from ventas.templatetags import vite

logger = logging.getLogger("inventory.packages")

# The Vite entry of the builder, an input of vite.django.config.js.
BUILDER_ENTRY = "src/entry/armar-paquete.tsx"


def builder_assets():
    """The tags of the island, or "" while the Vite build has no such entry.

    Without it the hidden field still holds the contents, so saving keeps them.
    """
    try:
        return vite.vite_asset(BUILDER_ENTRY)
    except ImproperlyConfigured:
        logger.warning("The Vite build has no %s: the package builder is off", BUILDER_ENTRY)
        return ""


def catalog():
    """What a package can bring: every product that is not a package, as the island needs it."""
    products = packages.stocked().select_related("category").order_by("name", "pk")
    return [
        {
            "id": product.pk,
            "name": product.name,
            "category": product.category.name,
            "price": format(product.price_per_kg, ".2f"),
            "unit": str(packages.unit_of(product)),
            "image": product.image_src,
            "active": product.is_active,
        }
        for product in products
    ]


def _contents_json(product):
    """The saved lines in the shape the island writes back (`packages.clean_lines`)."""
    return json.dumps(
        [
            {
                "product": line.product_id,
                "name": line.name,
                "amount": format(line.amount.normalize(), "f"),
                "unit": line.unit,
                "detail": line.detail,
                "is_extra": line.is_extra,
            }
            for line in packages.contents(product)
        ]
    )


def _save(form):
    """Write the product, its contents and its place on the landing, all or nothing."""
    try:
        with transaction.atomic():
            product = form.save(commit=False)
            packages.save_package(product, form.cleaned_data["serves"], form.cleaned_data["lineas"])
            save_landing(form, product)
    except ValidationError as error:
        form.add_error("portada", error)
        return None
    return product


def _page(request, form, product=None):
    return render(
        request,
        "inventory/package_form.html",
        {
            "form": form,
            "product": product,
            "is_update": product is not None,
            "catalog": catalog(),
            "landing": landing_block(form, product),
            "photo_upload": _photo_upload(product),
            "builder_assets": builder_assets(),
        },
    )


@panel_admin_required
def package_create(request):
    """Build a new package."""
    form = PackageForm(request.POST if request.method == "POST" else None)
    if form.is_valid() and (product := _save(form)):
        messages.success(request, f'Paquete "{product.name}" creado correctamente.')
        return redirect(address("paquetes"))
    return _page(request, form)


@panel_admin_required
def package_update(request, product_id):
    """Edit a package. A new price stops at the confirmation page of the product form."""
    product = get_object_or_404(Product, pk=product_id, package__isnull=False)
    # Read before the form is validated: validating overwrites the instance in place.
    old_price = product.price_per_kg
    serves = product.package.serves

    if request.method != "POST":
        initial = {"serves": serves, "lineas": _contents_json(product)}
        return _page(request, PackageForm(instance=product, initial=initial), product)

    form = PackageForm(request.POST, instance=product)
    if form.is_valid():
        change = services.PriceChange(
            old_price_per_kg=old_price,
            new_price_per_kg=form.cleaned_data["price_per_kg"],
            old_min_quantity_kg=product.min_quantity_kg,
            new_min_quantity_kg=product.min_quantity_kg,
            old_price_unit=Product.PriceUnit.PACKAGE,
            new_price_unit=Product.PriceUnit.PACKAGE,
        )
        if change.needs_confirmation and request.POST.get("confirm") != "1":
            context = {
                "product": product,
                "price_changed": True,
                "old_price_per_kg": old_price,
                "new_price_per_kg": change.new_price_per_kg,
                "hidden_fields": resend_fields(request.POST),
            }
            return render(request, "inventory/product_confirm_price_change.html", context)
        if _save(form):
            messages.success(request, f'Paquete "{product.name}" actualizado correctamente.')
            return redirect(address("paquetes"))
    return _page(request, form, product)
