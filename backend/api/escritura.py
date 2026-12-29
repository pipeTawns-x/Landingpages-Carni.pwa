"""Writing a product through the API with the rules of the panel form.

Nothing is decided here: the body becomes the data of `ProductForm` and `CutSpecForm`, and the
panel's own path saves it (`inventory.services.save_with_landing`), so the price history, the stock
ledger and every refusal are the same as in Inventario.
"""

from rest_framework.exceptions import ValidationError

from inventory import services
from inventory.forms import CutSpecForm, ProductForm
from inventory.models import CutSpec, Product
from panel.access import PANEL_SESSION_KEY

# The name in the JSON and the field of the panel form it fills.
FIELDS = {
    "nombre": "name",
    "categoria": "category",
    "descripcion": "description",
    "unidad": "price_unit",
    "precio_lista": "price_per_kg",
    "cantidad_minima": "min_quantity_kg",
    "existencia": "stock",
    "activo": "is_active",
    "imagen": "image_url",
    # The stock read before writing: the difference is applied, as the form does.
    "existencia_vista": "stock_seen",
}
UNITS = {"kg": "kg", "pieza": "piece", "paquete": "package"}
# A replacement carries the whole product; only the description and the photo may be left out.
WHOLE_PRODUCT = (
    "nombre",
    "categoria",
    "precio_lista",
    "unidad",
    "cantidad_minima",
    "existencia",
    "activo",
)
NEW_PRODUCT = {"unidad": "kg", "cantidad_minima": "0", "existencia": "0", "activo": True}

NOT_AN_OBJECT = "Manda un solo producto como objeto JSON."
UNKNOWN_FIELD = "Este campo no existe o no se puede escribir."
ONE_VALUE = "Manda un solo valor."
TRUE_OR_FALSE = "Manda true o false."
UNKNOWN_UNIT = "Usa kg, pieza o paquete."
MISSING = "Falta este campo: aquí se manda el producto completo."
NOT_SAVED = "No se pudo guardar el producto. Vuelve a intentarlo."


def _checked(body) -> dict:
    """The body as sent, once every key is known and every value is a single one."""
    if not isinstance(body, dict):
        raise ValidationError({"non_field_errors": [NOT_AN_OBJECT]})
    errors = {}
    for name, value in body.items():
        if name not in FIELDS:
            errors[name] = [UNKNOWN_FIELD]
        elif isinstance(value, dict | list):
            errors[name] = [ONE_VALUE]
        elif name == "activo" and not isinstance(value, bool):
            errors[name] = [TRUE_OR_FALSE]
        elif name == "unidad" and value not in UNITS:
            errors[name] = [UNKNOWN_UNIT]
    if errors:
        raise ValidationError(errors)
    return dict(body)


def _form_data(values: dict) -> dict:
    if "unidad" in values:
        values["unidad"] = UNITS[values["unidad"]]
    return {FIELDS[name]: "" if value is None else value for name, value in values.items()}


def _errors(*forms) -> dict:
    """The errors of the forms under the names of the JSON."""
    names = {field: name for name, field in FIELDS.items()}
    errors = {}
    for form in forms:
        for field, messages in form.errors.items():
            errors.setdefault(names.get(field, "non_field_errors"), []).extend(messages)
    return errors


def _save(request, data: dict, product: Product | None) -> Product:
    if product is None:
        spec, spec_data = CutSpec(), {}
    else:
        spec = CutSpec.objects.filter(product=product).first() or CutSpec(product=product)
        spec_data = services.bound_data(CutSpecForm(instance=spec))
        # A piece or a package always sells by the piece; the switch is only for a product that
        # is priced per kilo before and after this write.
        kilo = Product.PriceUnit.KG
        if product.price_unit != kilo or data.get("price_unit", kilo) != kilo:
            spec_data["sells_by_piece"] = False
    product_form = ProductForm(data, instance=product)
    spec_form = CutSpecForm(spec_data, instance=spec)
    if product_form.is_valid() and spec_form.is_valid():
        saved = services.save_with_landing(
            product_form, spec_form, request.session.get(PANEL_SESSION_KEY)
        )
        if saved is not None:
            return saved
    raise ValidationError(_errors(product_form, spec_form) or {"non_field_errors": [NOT_SAVED]})


def create(request, body) -> Product:
    return _save(request, _form_data(NEW_PRODUCT | _checked(body)), None)


def replace(request, product: Product, body) -> Product:
    values = _checked(body)
    missing = {name: [MISSING] for name in WHOLE_PRODUCT if name not in values}
    if missing:
        raise ValidationError(missing)
    return _save(request, _form_data(values), product)


def change(request, product: Product, body) -> Product:
    """Write only what was sent: the rest goes back exactly as the product has it."""
    sent = _form_data(_checked(body))
    data = services.bound_data(ProductForm(instance=product))
    # The stock seen is the one read just now, unless a new stock comes with the one it replaces.
    if "stock" not in sent:
        sent.pop("stock_seen", None)
    return _save(request, data | sent, product)


def remove(product: Product) -> dict:
    """Delete the product, or retire it when something points at it; say which and why."""
    outcome = services.delete_or_deactivate(product)
    if not outcome.deactivated:
        return {"resultado": "borrado", "detalle": "El producto se borró."}
    if outcome.packages:
        reason = f"Va dentro de {', '.join(outcome.packages)}"
    elif outcome.only_stock_history:
        reason = "Tiene entradas o conteos en el historial de inventario"
    else:
        reason = "Tiene pedidos registrados"
    return {
        "resultado": "retirado",
        "detalle": f"{reason}: se retiró de la tienda y no se borró.",
    }
