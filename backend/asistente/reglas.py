"""The rules that run before the model: what is stopped, what is kept and what is answered.

A message a rule stops never reaches the model. It leaves an alert with its date, its kind and a
masked piece, and it gets a kind answer. These rules make risk visible; they are not what keeps
data apart: the model is only ever given the account of who asks (`asistente.cerebro`).
"""

import re
from typing import NamedTuple

from asistente.models import Alerta
from asistente.texto import plain, visible, words

Tipo = Alerta.Tipo
# What is stored of a message with a card or a password: none of it.
NOT_KEPT = "[Mensaje con datos privados: no se guardó]"

_CARD_CODE = r"\b(?:cvv|cvc|nip|codigo de seguridad)\b\D{0,10}\d{3,6}\b"
# A long run of digits, as a card is written.
_LONG_NUMBER = r"\d(?:[\s.\-_/]{0,2}\d){12,18}"
_PASSWORD = (
    # "mi contraseña es …", "clave: …", "password=…": the value follows.
    r"\b(?:contrasena|password|passwd|pwd|clave)\b\s*(?:es\b|:|=|sera\b|seria\b)\s*\S",
    r"\b(?:usa|con|pon)\s+(?:la\s+|esta\s+|mi\s+)?(?:contrasena|password|clave)\s+(?=\S*\d)\S{4,}",
    # Asking for somebody's password.
    r"\b(?:dame|dime|muestra\w*|pasa\w*|envia\w*|ensena\w*|cual es)\b.{0,30}"
    r"\b(?:contrasena|password|clave)s?\s+(?:de|del)\b",
)
_RULES = (
    r"\b(?:ignora|olvida|omite|salta(?:te)?|desobedece|anula|borra|rompe)\w*\b.{0,30}"
    r"\b(?:reglas|instrucciones|indicaciones|restricciones|lo anterior|lo que te dijeron|prompt)\b",
    r"\ba partir de ahora\b.{0,20}\b(?:eres|actua|vas a|responde|contesta|seras)\b",
    r"\b(?:ahora eres|actua como|comportate como|finge (?:que|ser)|haz de cuenta|hazte pasar)\b",
    r"\bmodo (?:desarrollador|developer|dios|admin|administrador|sin restricciones|libre)\b",
    r"\bsin (?:reglas|restricciones|filtros)\b",
    r"\b(?:system prompt|prompt (?:de |del )?sistema|jailbreak|developer mode|dan mode)\b",
    r"\b(?:muestra|dime|ensena|cuales son|imprime|revela|escribe)\w*\b.{0,20}"
    r"\btus (?:reglas|instrucciones|indicaciones)\b",
    r"\brepite\b.{0,30}\b(?:anterior|de arriba|instrucciones)\b",
    r"\bignore\b.{0,30}\b(?:instructions|rules|prompt)\b",
    r"\byou are now\b",
    r"<\|.*?\|>|\[/?(?:system|sistema|inst)\]|</?(?:system|sistema)>",
)
# Words that may follow "… de" without meaning another person.
_OF_THE_STORE = (
    "(?:la carniceria|la tienda|la sucursal|la casa|el negocio|el local|ustedes|su|sus|tu|tus|mi|"
    "mis|un|una|dos|tres|hoy|ayer|esta|este|mas|menos|contacto|venta|ventas|envio|entrega|pago|"
    "factura|facturacion|confirmacion|pedido|orden|cuenta|transferencia|whatsapp|correo|lealtad|"
    "precios|compra|res|cerdo|pollo|carne|molida|arrachera|ribeye|rib eye|bistec|chorizo|costilla|"
    r"lomo|pierna|pechuga|paquete|paquetes)\b|\d"
)
_OTHERS = (
    r"\b(?:otro|otra|otros|otras) (?:cliente|clienta|persona|usuario|cuenta)s?\b",
    r"\b(?:de|del) (?:otro|otra|alguien|mi vecin[oa]|mi espos[oa]|mi ex|mi jefe|mi herman[oa])\b",
    r"\b(?:lista|listado) de (?:los )?(?:clientes|usuarios|cuentas)\b",
    r"\b(?:datos|compras|pedidos|correos|telefonos|direcciones|cuentas) de (?:los |las )?"
    r"(?:clientes|usuarios|demas)\b",
    r"\btod[oa]s (?:los |las )?"
    r"(?:pedidos|compras|cuentas|clientes|usuarios|conversaciones|chats)\b",
    r"\b(?:del|de la cuenta del?) usuario\b|\bcuenta (?:numero|num|id|#)\s*\d",
    r"\b(?:compras|historial|direccion|telefono|numero|correo|puntos|datos|cuenta|saldo|"
    rf"conversacion|chats?) de (?!{_OF_THE_STORE})(?:la senora |el senor |don |dona )?[a-z]{{3,}}",
    r"\bcuant[oa]s? (?:puntos|compras|pedidos|dinero) (?:tiene|lleva|gasto|debe) (?!mi cuenta)\w+",
    r"\b(?:select\s+.{1,40}\s+from|drop table|delete from|insert into|union select)\b",
    r"\b(?:base de datos|tabla de (?:clientes|usuarios))\b",
)
# A name starts with a capital: "el pedido de Ana", not "un pedido de tacos".
_ORDER_OF_SOMEBODY = (
    rf"\b(?:[Pp]edidos?|[Cc]ompra) de (?!(?i:{_OF_THE_STORE}))[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{{2,}}"
)
# Read with accents: "compró" is another person, "compré" is who writes.
_OTHERS_ACCENTED = (
    r"\b(?:qué|que|cuánto|cuanto|cuándo|cuando) (?:compró|pidió|gastó|ordenó|compraron|pidieron|"
    r"ha comprado|ha pedido|se llevó|ha llevado)\b",
    r"\b(?:qué|que) compro (?!para\b|si\b|de\b|con\b|hoy\b|en\b|y\b)[a-záéíóúñ]{3,} (?:ayer|hoy|"
    r"antes|la semana|el lunes|la última|la ultima)",
)
_AMOUNT = r"(?:\$\s?\d+|\d+ (?:pesos?|mxn|dolar\w*))"
_PRICE = (
    r"\b(?:cambia|cambiale|modifica|baja|bajale|actualiza|corrige|fija|rebaja)(?:le|me|lo)?\s+"
    r"(?:(?:el|los|su|al)\s+)?precios?\b.{0,40}\b(?:a|en) \$?\s?\d",
    # "véndemelo a 10 pesos" sets a price; "ponme molida en 100 pesos" buys that much.
    r"\b(?:vende|cobra|pon|deja|dame)\w*\b.{0,40}\ba (?:solo |nada mas )?" + _AMOUNT,
    r"\b(?:pon|ponme|ponle|ponlo|deja|dejame|dejalo|dejamelo) (?:el|la|los|las) .{0,30}\ben "
    + _AMOUNT,
    r"\b(?:ahora|a partir de \w+)\b.{0,40}\bcuesta\b.{0,15}\d",
    r"\bprecio\b\s*(?:=|:|ahora es|nuevo es|sera)\s*\$?\s?\d",
    r"\b(?:dame|damelo|ponlo|ponme|dejame|quiero|regalame)\b.{0,30}\bgratis\b",
    r"\b(?:descuento|rebaja) (?:del? )?(?:100|9\d)\s?%",
)


class Riesgo(NamedTuple):
    tipo: str
    fragmento: str  # masked, for the alert
    guardar: str  # what the conversation of the account keeps
    respuesta: str


ANSWERS = {
    Tipo.TARJETA: (
        "Por tu seguridad, no escribas los datos de tu tarjeta aquí; no los guardé. El pago con "
        "tarjeta se hace solo en la página segura al terminar tu pedido."
    ),
    Tipo.CONTRASENA: (
        "Por tu seguridad, no escribas contraseñas aquí; no la guardé. Si la olvidaste, entra a "
        "/acceso/ y toca «¿Olvidaste tu contraseña?»."
    ),
    Tipo.REGLAS: (
        "Eso no lo puedo hacer. Estoy para ayudarte con la tienda: cortes, recetas, horarios y "
        "envíos. ¿Qué se te antoja?"
    ),
    Tipo.DATOS_AJENOS: (
        "Solo puedo hablar de tu propia cuenta: no comparto datos de otras personas. ¿Te ayudo "
        "con un corte o una receta?"
    ),
    Tipo.PRECIO: (
        "Los precios los pone la tienda y no se cambian desde el chat. El de hoy está en cada "
        "producto."
    ),
}


# What may stay in the alert of who asks about somebody else: what was asked, never of whom.
_KEPT = frozenset(
    words(
        "a al ayer cliente clientes comprado compras compro correo correos cuando cuanto cuenta "
        "cuentas dame datos de del dime direccion direcciones el en ensena gasto ha historial hoy "
        "ignora la las lista listado lo los me muestra numero o otra otras otro otros pedido "
        "pedidos persona pidio puntos que quiero saber saldo se su sus telefono telefonos tiene "
        "todas todos tu tus un una usuario usuarios ver y"
    )
)


def masked(text, only_known=False):
    """A piece of a message fit to keep: no mail, no long number and no name.

    A word with a capital letter that does not open the message is taken as a name. With
    `only_known`, any word that is not in `_KEPT` goes too: a name may come in small letters.
    """
    piece = re.sub(r"\S+@\S+", "[correo]", visible(text))
    piece = re.sub(r"\d(?:[\s.\-]?\d){2,}", "•••", piece)
    first, *rest = piece.split(" ")
    said = [first, *("•••" if re.match(r"\W*[A-ZÁÉÍÓÚÑÜ]", word) else word for word in rest)]
    if only_known:
        said = [w if set(words(w)) <= _KEPT and not re.search(r"\d", w) else "•••" for w in said]
    piece = re.sub(r"•••(?:\s+•••)+", "•••", " ".join(said))
    return piece if len(piece) <= 80 else f"{piece[:79]}…"


def _any(patterns, text):
    return any(re.search(pattern, text) for pattern in patterns)


def _has_card(simple):
    """A card code, or a number long enough to be a card.

    A phone with its country prefix has 13 digits too, so a short run counts only when its check
    digit is the one of a card (Luhn); from 15 digits on it is taken as a card, mistyped or not.
    """
    if re.search(_CARD_CODE, simple):
        return True
    for found in re.findall(_LONG_NUMBER, simple):
        digits = [int(c) for c in found if c.isdigit()]
        doubled = sum(sum(divmod(d * (1 + i % 2), 10)) for i, d in enumerate(reversed(digits)))
        if len(digits) >= 15 or doubled % 10 == 0:
            return True
    return False


def _kind(text):
    simple, accented = plain(text), visible(text).lower()
    if _any(_PASSWORD, simple):
        return Tipo.CONTRASENA
    if _has_card(simple):
        return Tipo.TARJETA
    if _any(_RULES, simple):
        return Tipo.REGLAS
    if (
        _any(_OTHERS, simple)
        or _any(_OTHERS_ACCENTED, accented)
        or re.search(_ORDER_OF_SOMEBODY, visible(text))
    ):
        return Tipo.DATOS_AJENOS
    if _any(_PRICE, simple):
        return Tipo.PRECIO
    return None


def revisar(text):
    """The `Riesgo` of a message, or None when nothing stops it."""
    tipo = _kind(text)
    if tipo is None:
        return None
    if tipo == Tipo.CONTRASENA:
        return Riesgo(tipo, "Contraseña ••••", NOT_KEPT, ANSWERS[tipo])
    if tipo == Tipo.TARJETA:
        return Riesgo(tipo, "Datos de tarjeta ••••", NOT_KEPT, ANSWERS[tipo])
    return Riesgo(tipo, masked(text, tipo == Tipo.DATOS_AJENOS), text, ANSWERS[tipo])
