"""Function-based views for the inventory app.

Implements the EBAC M13 "Django Views" practice: five FBVs (list, detail,
create, update, delete) backed by ModelForms, `get_object_or_404`,
`django.contrib.messages`, and POST-redirect-GET. The business rules (price
confirmation, delete or deactivate, when a cut spec is stored) live in
`inventory.services`; the views only translate them into pages and messages.

They are the products section of the panel, mounted at `/panel/productos/`, and
every one is wrapped in `panel_admin_required`: only an admin whose session a
Supabase handoff opened gets in, not just any Django user.
"""

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from inventory import packages, pricing, services, storage, views_sizes
from inventory.forms import CutSpecForm, ProductForm
from inventory.models import Category, CutSpec, LandingPick, Product
from inventory.sources import InventoryError
from panel.access import PANEL_SESSION_KEY, panel_admin_required
from ventas import services as ventas_services
from ventas.views.acceso import publishable_key

PRODUCTS_PER_PAGE = 20


def _photo_upload(product):
    """What the browser needs to upload a photo of a saved product with the admin's session.

    Only public values: the project URL, the publishable key and the bucket. A product that is
    not saved yet has no folder in the bucket, and a site without the publishable key cannot
    sign the upload: both get nothing.
    """
    key = publishable_key()
    if product is None or product.pk is None or not key:
        return None
    return {
        "supabase_url": settings.SUPABASE_URL,
        "supabase_key": key,
        "bucket": storage.BUCKET,
        "accept": storage.ACCEPT,
        "max_bytes": storage.MAX_BYTES,
        "product_id": product.pk,
    }


STOCK_CHANGED = (
    "La existencia cambió mientras editabas (por ejemplo, una venta) y ya no alcanza para ese "
    "número. Recarga la página, revisa la existencia y guarda de nuevo. No se guardó nada."
)
STOCK_REFUSED = "No se pudo cambiar la existencia: {detail}. No se guardó nada."


def _stock_refusal(error):
    """The message for a stock change the ledger refused; the whole save was rolled back."""
    if error.code == "insufficient_stock":
        return STOCK_CHANGED
    if error.code == "invalid_amount":
        return STOCK_REFUSED.format(detail="un producto por pieza se cuenta en piezas enteras")
    return STOCK_REFUSED.format(detail=error.code)


def _piece_context(product, spec):
    """What the form shows about the piece of a kilo product that is also sold by the piece.

    The price of a piece is not stored: it is the weight of a piece times the price per kilo
    (`pricing.piece_price`). Both are None unless the product is priced per kilo, sells by pieces
    and its spec gives a weight, so the page can leave the line out.
    """
    weight = getattr(spec, "avg_piece_weight_kg", None)
    if (
        product is None
        or product.price_unit != Product.PriceUnit.KG
        or "pieces" not in (product.sale_modes or [])
        or not weight
        or weight <= 0
    ):
        return {"piece_weight_kg": None, "piece_price": None}
    return {
        "piece_weight_kg": weight,
        "piece_price": pricing.piece_price(product, weight),
    }


def landing_block(form, product=None):
    """What «Mostrar en la portada» draws: each section, how full it is and who is there."""
    if form.is_bound:
        checked = form.data.getlist("portada")
    else:
        checked = packages.sections_of(product) if product else []
    chosen = {}
    for pick in LandingPick.objects.select_related("product").order_by("position", "pk"):
        # A product taken out of the store keeps its place without showing: she has to know.
        name = pick.product.name if pick.product.is_active else f"{pick.product.name} (desactivado)"
        chosen.setdefault(pick.section, []).append(name)
    return [
        {
            "value": section.value,
            "label": section.label,
            "count": len(chosen.get(section.value, [])),
            "limit": packages.SECTION_LIMITS[section],
            "names": ", ".join(chosen.get(section.value, [])),
            "checked": section.value in checked,
        }
        for section in LandingPick.Section
    ]


def save_landing(form, product):
    """Write the sections she marked, when the block was on the page (`LandingFields`)."""
    if form.cleaned_data["portada_shown"]:
        packages.save_picks(product, form.cleaned_data["portada"])


def _save_product(request, product_form, spec_form):
    """Save the product and its place on the landing, or neither: the errors stay on the form."""
    try:
        with transaction.atomic():
            product = services.save_product(
                product_form, spec_form, request.session.get(PANEL_SESSION_KEY)
            )
            save_landing(product_form, product)
    except (InventoryError, ventas_services.GatewayError) as error:
        product_form.add_error("stock", _stock_refusal(error))
    except ValidationError as error:
        product_form.add_error("portada", error)
    else:
        return product
    return None


def resend_fields(data):
    """Every value of a form, repeated ones too, for the confirmation page to send again."""
    return [
        (key, value)
        for key, values in data.lists()
        if key not in ("csrfmiddlewaretoken", "confirm")
        for value in values
    ]


def _render_form(request, product_form, spec_form, product=None):
    context = {
        "product_form": product_form,
        "spec_form": spec_form,
        "is_update": product is not None,
    }
    if product is not None:
        context["product"] = product
    context["photo_upload"] = _photo_upload(product)
    return render(request, "inventory/product_form.html", context)


@panel_admin_required
def product_list(request):
    """List products, paginated, with optional free-text search and category filter."""
    query = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "").strip()

    # The pk breaks ties between products with the same name, so a product
    # cannot appear on two pages (or on none) when the list is paginated.
    products = Product.objects.select_related("category", "package").order_by("name", "pk")

    if query:
        products = products.filter(Q(name__icontains=query) | Q(description__icontains=query))

    # A hand-edited or stale query string must not break the list: a category
    # that is not a number is ignored instead of raising ValueError. It has to
    # be isdecimal(), not isdigit(): "²" passes isdigit() but int("²") raises.
    if category_id.isdecimal():
        products = products.filter(category_id=int(category_id))
    else:
        category_id = ""

    # get_page() never raises: a non-numeric page falls back to the first one
    # and a page below 1 or past the end to the last, so a stale link still
    # shows a list.
    paginator = Paginator(products, PRODUCTS_PER_PAGE)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "products": page_obj,
        "page_obj": page_obj,
        # The chips count every product of a category, whatever the search says.
        "categories": Category.objects.annotate(product_count=Count("products")),
        "total_products": Product.objects.count(),
        "query": query,
        "selected_category": category_id,
    }
    return render(request, "inventory/product_list.html", context)


@panel_admin_required
def product_detail(request, product_id):
    """Show a single product and its cut spec, if it has one; of a package, what it brings."""
    products = Product.objects.select_related("category", "package")
    product = get_object_or_404(products, pk=product_id)
    context = {"product": product, "spec": CutSpec.objects.filter(product=product).first()}
    if packages.is_package(product):
        contents = packages.contents(product)
        context |= {
            "contents": contents,
            "supply": packages.supply(product),
            "parts_total": packages.parts_total(contents),
        }
    return render(request, "inventory/product_detail.html", context)


@panel_admin_required
def product_create(request):
    """Create a product and, optionally, its cut spec."""
    if request.method == "POST":
        product_form = ProductForm(request.POST)
        spec_form = CutSpecForm(request.POST)

        if product_form.is_valid() and spec_form.is_valid():
            product = _save_product(request, product_form, spec_form)
            if product:
                messages.success(request, f'Producto "{product.name}" creado correctamente.')
                return redirect("inventory:detail", product_id=product.id)
    else:
        product_form = ProductForm()
        spec_form = CutSpecForm()

    context = {
        "product_form": product_form,
        "spec_form": spec_form,
        "is_update": False,
        "photo_upload": None,
        "landing": landing_block(product_form),
        **_piece_context(None, None),
        **views_sizes.sizes_context(None),
    }
    return render(request, "inventory/product_form.html", context)


@panel_admin_required
def product_update(request, product_id):
    """Update a product and its cut spec.

    If `price_per_kg` or `min_quantity_kg` changes, the change is not saved
    immediately: a confirmation page shows the before/after values and the
    save only happens once the user resubmits with `confirm=1`.
    """
    product = get_object_or_404(Product, pk=product_id)
    if packages.is_package(product):
        # A package is edited in its builder: this form would give it stock of its own.
        return redirect("inventory:package_update", product_id=product.pk)
    try:
        spec = product.spec
    except CutSpec.DoesNotExist:
        # Unsaved instance on purpose: a GET must never write to the database.
        # The row is created only when the form is submitted with data.
        spec = CutSpec(product=product)

    # Read the stored values before the forms are built: validating a
    # ModelForm overwrites the instance in place, so afterwards the "old"
    # values would already be the new ones.
    old_price_per_kg = product.price_per_kg
    old_min_quantity_kg = product.min_quantity_kg
    old_price_unit = product.price_unit

    if request.method == "POST":
        product_form = ProductForm(request.POST, instance=product)
        spec_form = CutSpecForm(request.POST, instance=spec)

        if product_form.is_valid() and spec_form.is_valid():
            change = services.PriceChange(
                old_price_per_kg=old_price_per_kg,
                new_price_per_kg=product_form.cleaned_data["price_per_kg"],
                old_min_quantity_kg=old_min_quantity_kg,
                new_min_quantity_kg=product_form.cleaned_data["min_quantity_kg"],
                old_price_unit=old_price_unit,
                new_price_unit=product_form.instance.price_unit,
            )

            if change.needs_confirmation and request.POST.get("confirm") != "1":
                hidden_fields = resend_fields(request.POST)
                context = {
                    "product": product,
                    "price_changed": change.price_changed,
                    "min_quantity_changed": change.min_quantity_changed,
                    "unit_changed": change.unit_changed,
                    "old_unit_label": Product.PriceUnit(change.old_price_unit).label,
                    "new_unit_label": Product.PriceUnit(change.new_price_unit).label,
                    "old_price_per_kg": change.old_price_per_kg,
                    "new_price_per_kg": change.new_price_per_kg,
                    "old_min_quantity_kg": change.old_min_quantity_kg,
                    "new_min_quantity_kg": change.new_min_quantity_kg,
                    "hidden_fields": hidden_fields,
                }
                return render(request, "inventory/product_confirm_price_change.html", context)

            saved = _save_product(request, product_form, spec_form)
            if saved:
                messages.success(request, f'Producto "{saved.name}" actualizado correctamente.')
                return redirect("inventory:detail", product_id=saved.id)
    else:
        product_form = ProductForm(instance=product)
        spec_form = CutSpecForm(instance=spec)

    context = {
        "product_form": product_form,
        "spec_form": spec_form,
        "is_update": True,
        "product": product,
        "photo_upload": _photo_upload(product),
        "landing": landing_block(product_form, product),
        **_piece_context(product, spec),
        **views_sizes.sizes_context(product),
    }
    return render(request, "inventory/product_form.html", context)


@panel_admin_required
def product_delete(request, product_id):
    """Delete a product, unless it has order history or goes in a package — then deactivate it.

    `services.delete_or_deactivate` decides which of the two happens; this
    view only words the result.
    """
    product = get_object_or_404(Product.objects.select_related("category"), pk=product_id)

    if request.method == "POST":
        outcome = services.delete_or_deactivate(product)

        if outcome.packages:
            messages.warning(
                request,
                f'"{product.name}" va dentro de {", ".join(outcome.packages)}, así que se '
                "desactivó en lugar de eliminarse. "
                + (
                    "Ese paquete no se vende hasta que lo cambies por otro."
                    if len(outcome.packages) == 1
                    else "Esos paquetes no se venden hasta que lo cambies por otro."
                ),
            )
        elif outcome.deactivated:
            messages.warning(
                request,
                f'"{product.name}" tiene pedidos registrados, así que se desactivó '
                "en lugar de eliminarse para conservar el historial.",
            )
        else:
            success = f'"{product.name}" se eliminó correctamente.'
            if outcome.favorites_removed:
                # favorites.product_id cascades in the database, so those rows
                # disappear with the product. Say it instead of hiding it.
                success += (
                    f" También se quitó de {outcome.favorites_removed} "
                    f"lista{'s' if outcome.favorites_removed != 1 else ''} de favoritos."
                )
            messages.success(request, success)

        return redirect("inventory:list")

    references = services.find_references(product)
    packages_with_it = packages.brought_by(product)
    context = {
        "product": product,
        "order_count": references.orders,
        "favorite_count": references.favorites,
        "packages_with_it": packages_with_it,
        "deactivates": bool(references.orders or packages_with_it),
    }
    return render(request, "inventory/product_confirm_delete.html", context)
