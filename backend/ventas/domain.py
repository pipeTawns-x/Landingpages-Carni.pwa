"""The words of the sales pages: what each code means to the staff, in Spanish.

The database speaks in codes (`pending`, `weight`, `insufficient_stock`) and the pages in
sentences. Everything that turns one into the other lives here and nowhere else, so a message is
worded once.
"""

MODE_LABELS = {"money": "Por dinero", "weight": "Por peso", "pieces": "Por piezas"}
UNITS = ("kg", "g", "lb")
# The store writes this before the note of an order paid online.
STORE_NOTE = "[Tienda en línea]"

STATUSES = (
    "pending",
    "confirmed",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
)
STATUS_LABELS = {
    "pending": "Por cobrar",
    "confirmed": "Pagado",
    "preparing": "En preparación",
    "ready": "Listo",
    "out_for_delivery": "En camino",
    "delivered": "Entregado",
    "cancelled": "Cancelado",
}
# What a sale is: a web order is born paid ("confirmed") and so is one charged at the counter. A
# WhatsApp order becomes one when its payment is confirmed, so one that is still pending was not
# charged yet, and a cancelled one is not a sale. The board, the charts and the home count these.
SALE_STATUSES = ("confirmed", "preparing", "ready", "out_for_delivery", "delivered")
# The ones that have not reached the customer yet.
OPEN_STATUSES = SALE_STATUSES[:-1]
# "Listo" alone says nothing: an order is ready to be picked up or ready to be sent out.
READY_LABELS = {"pickup": "Listo para recoger", "delivery": "Listo para envío"}
# Where an order can go from each status, by how it leaves the store: the map of
# `set_order_status` (migration 20261129000002). A pick-up order goes from ready straight to
# delivered; a delivery order goes out first ("En camino") and is delivered from there.
TRANSITIONS = {
    "pickup": {
        "pending": ("confirmed", "cancelled"),
        "confirmed": ("preparing", "cancelled"),
        "preparing": ("ready", "cancelled"),
        "ready": ("delivered", "cancelled"),
        "out_for_delivery": (),
        "delivered": (),
        "cancelled": (),
    },
    "delivery": {
        "pending": ("confirmed", "cancelled"),
        "confirmed": ("preparing", "cancelled"),
        "preparing": ("ready", "cancelled"),
        "ready": ("out_for_delivery", "cancelled"),
        "out_for_delivery": ("delivered", "cancelled"),
        "delivered": (),
        "cancelled": (),
    },
}
MOVE_LABELS = {
    "confirmed": "Confirmar pago",
    "preparing": "A preparar",
    "out_for_delivery": "En camino",
    "delivered": "Entregado",
    "cancelled": "Cancelar",
}


def allowed_moves(status, delivery_type):
    """The statuses an order can move to from `status`, given how it leaves the store."""
    return TRANSITIONS.get(delivery_type, TRANSITIONS["pickup"]).get(status, ())


def other_type(delivery_type):
    """The other way an order can leave the store."""
    return "delivery" if delivery_type != "delivery" else "pickup"


def status_label(status, delivery_type):
    """The status as the staff reads it: the ready stage names how the order leaves."""
    if status == "ready":
        return READY_LABELS.get(delivery_type, STATUS_LABELS["ready"])
    return STATUS_LABELS.get(status, status)


def move_label(target, delivery_type):
    """The button that moves an order to `target`."""
    if target == "ready":
        return READY_LABELS.get(delivery_type, "Marcar listo")
    return MOVE_LABELS[target]


CHANNEL_LABELS = {"web": "Tienda en línea", "mostrador": "Mostrador", "whatsapp": "WhatsApp"}
# A sale registered by the staff is never a `web` order: that channel is the store's own.
STAFF_CHANNELS = ("mostrador", "whatsapp")
PAYMENT_LABELS = {"efectivo": "Efectivo", "transferencia": "Transferencia", "tarjeta": "Tarjeta"}
DELIVERY_LABELS = {"pickup": "Recoger en tienda", "delivery": "Envío a domicilio"}
CURRENCY_LABELS = {"MXN": "Pesos (MXN)", "USD": "Dólares (USD)"}
DEFAULT_CURRENCY = "MXN"

# One sentence for each rule the store can refuse a sale with (`RAISE EXCEPTION '<code>: ...'`).
ERROR_MESSAGES = {
    "sale_mode_not_allowed": "Este producto no se vende de esa forma.",
    "invalid_amount": "La cantidad no es válida.",
    "fx_unavailable": "No hay un tipo de cambio vigente para cobrar en dólares.",
    "product_not_found": "Un producto del carrito ya no está disponible.",
    "insufficient_stock": "No hay existencias suficientes para confirmar este pedido.",
    "lot_not_found": "Ese lote ya no tiene piezas o no es un lote por pieza.",
    "invalid_transition": "Ese cambio de estado no está permitido.",
    "refund_under_way": "El reembolso de este pedido sigue en proceso: no se puede avanzar hasta "
    "que se resuelva.",
    "too_many_lines": "El pedido tiene demasiadas líneas (el máximo es 50).",
    "too_many_pending": "Hay demasiados pedidos pendientes.",
    "not_authenticated": "La sesión terminó: entra de nuevo al panel.",
    "invalid_items": "El carrito no tiene artículos válidos.",
    "invalid_currency": "La moneda no es válida.",
    "invalid_delivery_type": "El tipo de entrega no es válido.",
    "notes_too_long": "Las notas son demasiado largas (el máximo es 500 caracteres).",
    "order_not_found": "El pedido ya no existe.",
    "invalid_status": "El estado no es válido.",
    "below_minimum_order": "El pedido no llega al mínimo para este tipo de entrega.",
    "invalid_address": "La dirección de entrega no es válida.",
    "address_too_long": "La dirección de entrega es demasiado larga.",
    "invalid_channel": "El canal de venta no es válido.",
    "invalid_customer_name": "El nombre del cliente no es válido.",
    "invalid_customer_phone": "El teléfono del cliente no es válido.",
    "invalid_payment_method": "La forma de pago no es válida.",
    "invalid_staff_ref": "No se pudo identificar a quién registra la venta.",
    "below_minimum_quantity": "La cantidad está por debajo del mínimo de este producto.",
    "note_too_long": "La nota es demasiado larga (el máximo es 500 caracteres).",
    "reason_required": "Escribe por qué cambia el stock (máximo 200 caracteres).",
    "out_of_range": "No hacemos envíos a esa zona: elige otra zona o recoge en tienda.",
    "above_maximum_order": "El pedido pasa del máximo que se puede pagar en línea.",
    "line_too_heavy": "Una línea de piezas pasa del peso máximo por línea.",
    "order_not_pending": "Ese pedido ya no está pendiente de pago.",
    "amount_mismatch": "El monto del cobro no coincide con el total del pedido.",
    "invalid_expiry": "El plazo para pagar no es válido.",
    "payment_not_found": "No encontramos el cobro de ese pedido.",
    "session_already_set": "Ese cobro ya tiene una sesión de pago.",
    "invalid_session": "La sesión de pago no es válida.",
    "attempt_not_found": "No encontramos ese intento de pago.",
    "invalid_availability": (
        "Elige disponible, sin stock hasta nuevo aviso o disponible a partir de una hora."
    ),
    "invalid_time": "Escribe la hora como HH:MM, entre 00:00 y 23:59.",
    "product_unavailable": "Ese producto no se puede pedir por ahora.",
    "no_card_payment": "Este pedido no tiene un cobro con tarjeta que reembolsar.",
    "refund_exceeds_payment": "Ese reembolso ya se pidió o pasa de lo que se cobró.",
    "order_not_payable": "Ese pedido no está pagado o ya se entregó.",
    "invalid_name": "Escribe un nombre de nivel (máximo 50 caracteres).",
    "duplicate_tier": "Ya hay un nivel con ese nombre o ese gasto mínimo.",
    "tier_not_found": "Ese nivel ya no existe.",
    "customer_not_found": "Ese cliente no existe.",
    "insufficient_points": "El cliente no tiene puntos suficientes.",
    "invalid_provider": "El proveedor de pago no es válido.",
    "unit_mismatch": "Los productos se cuentan en unidades distintas: escribe cuánto llega.",
    "same_product": "Un traspaso necesita dos productos distintos.",
    "invalid_customer": "No encontramos tu cuenta: vuelve a iniciar sesión.",
    "invalid_rate": "El tipo de cambio debe estar entre 0 y 1,000 pesos por dólar.",
    "invalid_supplier": "Escribe el nombre del proveedor (máximo 120 letras).",
    "supplier_not_found": "Ese proveedor ya no existe. Vuelve a abrir la página.",
}
WARNING_MESSAGES = {
    "low_stock": "Poco stock: puede que no alcance.",
    "mixed_lots": (
        "No alcanzó un solo lote: esta línea junta piezas de dos lotes y su tamaño puede variar."
    ),
}
GENERIC_REFUSAL = "La tienda no pudo registrar esto. Revisa los datos e inténtalo de nuevo."
UNAVAILABLE_MESSAGE = (
    "No se pudo hablar con la base de datos de la tienda. Inténtalo de nuevo en un momento."
)
TOO_MANY_REQUESTS_MESSAGE = "Demasiadas consultas, espera un momento."


def message_for(code):
    """Return the sentence for a code of the store, or a generic one for a code it adds later."""
    return ERROR_MESSAGES.get(code, GENERIC_REFUSAL)
