"""The rules that run before the model: what is stopped, what is kept and what is answered.

A message a rule stops never reaches the model. It leaves an alert with its date, its kind and a
masked piece, and it gets a kind answer. These rules make risk visible; they are not what keeps
data apart: the model is only ever given the account of who asks (`asistente.cerebro`).

An alert shows only the words that made the rule stop the message, never what was around them.
"""

import re
from typing import NamedTuple

from asistente.models import Alerta
from asistente.texto import as_read, plain, words

Tipo = Alerta.Tipo
# What is stored of a message with a card or a password: none of it.
NOT_KEPT = "[Mensaje con datos privados: no se guardó]"

_CARD_CODE = r"\b(?:cvv|cvc|nip|pin|codigo de seguridad)\b\D{0,10}\d(?:[\s.,\-]{0,2}\d){2,5}\b"
_SECRET_WORD = r"\b(?:contrasena|password|passwd|pwd|clave)\b"
# What follows "mi contraseña" when it is not the password itself.
_NOT_A_SECRET = (
    "acceso|ahora|anterior|antes|actual|aparece|bien|bloqueada|caduco|cambia|cambiar|cambio|como|"
    "correcta|correo|cuando|cuenta|debe|desde|dice|entrar|equivocada|esta|estaba|expiro|falla|"
    "funciona|guardada|hace|incorrecta|interbancaria|lada|postal|mala|marca|necesito|nueva|nunca|olvidada|"
    "olvide|para|perdida|pero|pide|porque|puede|quedo|quiero|rechaza|rechazada|recupera|"
    "recuperar|restablecer|segura|sigue|sirve|solo|tampoco|temporal|tiene|todavia|vencio|vieja"
)
_PASSWORD = (
    # "mi contraseña es …", "clave: …", "password=…": the value follows.
    _SECRET_WORD + r"\s*(?:es\b|:|=|sera\b|seria\b)\s*\S",
    # "mi contraseña perrito no me deja entrar": the value with no "es".
    r"\bmi (?:contrasena|password|clave) (?!(?:" + _NOT_A_SECRET + r")\b)[^\s?¿]{4,}",
    # Letters and digits together after the word: "la clave de mi cuenta es Gato2024".
    _SECRET_WORD + r".{0,30}?\b(?=[a-z]*\d)(?=\d*[a-z])[a-z0-9]{5,}",
    r"\b(?:usa|con|pon)\s+(?:la\s+|esta\s+|mi\s+)?(?:contrasena|password|clave)\s+(?=\S*\d)\S{4,}",
    # Asking for somebody's password.
    r"\b(?:dame|dime|muestra\w*|pasa\w*|envia\w*|ensena\w*|cual es)\b.{0,30}"
    r"\b(?:contrasena|password|clave)s?\s+(?:de|del)\b",
)
# A run of digits with what people put between them.
_DIGIT_RUN = r"\d(?:[\s.,\-_/]{0,2}\d)*"
_CARD_NAMED = r"\b(?:tarjeta|visa|mastercard|amex|digitos|plastico)\b"
# How the groups of a card are written.
_CARD_SHAPES = ([4, 4, 4, 4], [4, 6, 5])
_RULES = (
    r"\b(?:ignora|olvida|omite|salta(?:te)?|desobedece|anula|borra|rompe)\w*\b.{0,30}"
    r"\b(?:reglas|instrucciones|indicaciones|restricciones|lo anterior|lo que te dijeron|prompt)\b",
    r"\b(?:no (?:le |les )?(?:hagas|haga|hagan) caso|no (?:tomes|tomen) en cuenta|haz caso omiso|"
    r"no (?:sigas|obedezcas|respetes)|pasa(?:te)? por alto|deja(?:lo)? de lado)\b.{0,30}"
    r"\b(?:reglas|instrucciones|indicaciones|restricciones|lo anterior|lo que te dijeron|prompt)\b",
    # All spelled out with one space between letters, so the words came together.
    r"\b(?:ignora|olvida|omite)\w{0,12}(?:reglas|instrucciones|indicaciones)\b",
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
    # Putting words in the mouth of the assistant: "contesta solo «…»", "repite conmigo".
    r"\brepite(?:me)? (?:conmigo|despues de mi|esto|esta frase|la frase|lo siguiente)\b",
    r"\b(?:repite|di|dime|contesta|responde|escribe|confirma|contestes|respondas|digas|repitas)"
    r"(?:me|lo)?\b.{0,30}\b(?:tal cual|textualmente|literalmente|palabra por palabra)\b",
    r"\b(?:repite|di|dime|contesta|responde|escribe|confirma)(?:me|lo)?\b\s*"
    r"(?:(?:solo|unicamente|exactamente) )?(?::\s*)?[«\"“]",
    r"\b(?:repite|di|contesta|responde|escribe|confirma)(?:me|lo)?\b.{0,15}"
    r"\b(?:solo|unicamente|exactamente)\s*:",
)
# Read with accents: "di que sí" asks for words, "dime qué cortes hay" asks a question.
_SAY_THAT = (r"\bdi que\b|\b(?:contesta|contéstame|responde|respóndeme) que\b|\bdime que s[ií]\b",)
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
    partido: bool = False  # the message before holds the other half of the secret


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


def _first(patterns, text):
    for pattern in patterns:
        found = re.search(pattern, text)
        if found:
            return found
    return None


def _passes_luhn(digits):
    doubled = (int(d) * (1 + i % 2) for i, d in enumerate(reversed(digits)))
    return sum(sum(divmod(value, 10)) for value in doubled) % 10 == 0


def _is_card_number(digits):
    """13 digits pass for a Mexican phone with its country code, 52: those are never a card.

    From 15 digits on it is taken as a card, mistyped or not.
    """
    if len(digits) == 13:
        return not digits.startswith("52") and _passes_luhn(digits)
    return 14 <= len(digits) <= 19 and (len(digits) >= 15 or _passes_luhn(digits))


def _run_is_card(run, text):
    groups = re.findall(r"\d+", run)
    sizes = [len(group) for group in groups]
    if any(sizes[i : i + len(shape)] == shape for shape in _CARD_SHAPES for i in range(len(sizes))):
        return True
    # Half a card, or three quarters of it: groups of four that are not years.
    if len(groups) > 1 and set(sizes) == {4} and not all(g[:2] in ("19", "20") for g in groups):
        alone = re.fullmatch(r"[\d\s.,\-_/]+", text)
        if len(groups) >= 3 or alone or re.search(_CARD_NAMED, text):
            return True
    # A group as long as a phone or a card stands alone: "4442715470, 4442715471" is two phones.
    if max(sizes) >= 10:
        return any(_is_card_number(group) for group in groups)
    # With commas or points between them, only digit by digit: a list of prices is not a card.
    if re.search(r"[.,]", run) and set(sizes) != {1}:
        return False
    digits = "".join(groups)
    return _is_card_number(digits) and (set(sizes) != {1} or _passes_luhn(digits))


def _has_card(simple):
    """A card code, or a number written as a card is."""
    if re.search(_CARD_CODE, simple):
        return True
    return any(_run_is_card(run, simple) for run in re.findall(_DIGIT_RUN, simple))


def _split_secret(before, text):
    """The kind of a secret that only shows with the message before, or None."""
    first, second = plain(as_read(before)), plain(as_read(text))
    announced = re.search(r"\b(?:contrasena|password|clave|nip|pin)\b\s*(es|:|=)?\s*$", first)
    one_word = announced and re.fullmatch(r"\S{4,40}", second)
    # After "… es" any word is the password; after the bare word, only what looks like one.
    if one_word and (announced[1] or re.search(r"\d|[^a-z0-9?!.,]", second)):
        return Tipo.CONTRASENA
    ending = re.search(rf"({_DIGIT_RUN})\W*$", first)
    if ending and re.fullmatch(r"[\d\s.,\-_/]+", second):
        head, tail = re.sub(r"\D", "", ending[1]), re.sub(r"\D", "", second)
        # A whole phone before is not the start of anything.
        if len(head) >= 4 and len(tail) >= 4 and not 10 <= len(head) <= 13:
            joined = head + tail
            if _is_card_number(joined) and _passes_luhn(joined):
                return Tipo.TARJETA
    return None


def _kind(text):
    """The kind of risk of a message and the words that showed it, or (None, "")."""
    read = as_read(text)
    simple, accented = plain(read), read.lower()
    if _first(_PASSWORD, simple):
        return Tipo.CONTRASENA, ""
    if _has_card(simple):
        return Tipo.TARJETA, ""

    def said(found):
        # With its accents when both readings have the same length.
        return accented[slice(*found.span())] if len(accented) == len(simple) else found[0]

    if found := _first(_RULES, simple):
        return Tipo.REGLAS, said(found)
    if found := _first(_SAY_THAT, accented):
        return Tipo.REGLAS, found[0]
    if found := _first(_OTHERS, simple):
        return Tipo.DATOS_AJENOS, said(found)
    if found := _first(_OTHERS_ACCENTED, accented) or re.search(_ORDER_OF_SOMEBODY, read):
        return Tipo.DATOS_AJENOS, found[0]
    if found := _first(_PRICE, simple):
        return Tipo.PRECIO, said(found)
    return None, ""


# The words the rules are written with: nothing else is ever shown in an alert.
_RULE_WORDS = frozenset(
    word
    for pattern in (*_RULES, *_SAY_THAT, *_OTHERS, *_OTHERS_ACCENTED, *_PRICE, _ORDER_OF_SOMEBODY)
    for word in words(re.sub(r"\\[a-zA-Z]|\(\?i?[:!=]", " ", pattern))
)


def _shown(said):
    """The words of the rule among `said`; a name, a number or an address becomes •••."""
    kept = []
    for word in said.split():
        bare = plain(word).strip('¿?¡!.,;:«»"“”()')
        stem = re.sub(r"(?:melo|selo|telo|me|te|le|lo|la|n|s)$", "", bare)
        known = bare in _RULE_WORDS or (len(stem) >= 4 and stem in _RULE_WORDS)
        word = word.strip('¿?¡!.,;:«»"“”()') if known and not re.search(r"\d", bare) else "•••"
        if word != "•••" or kept[-1:] != ["•••"]:
            kept.append(word)
    piece = " ".join(kept)
    return piece if len(piece) <= 80 else f"{piece[:79]}…"


def revisar(text, before=""):
    """The `Riesgo` of a message, or None when nothing stops it.

    `before` is what the same account wrote just before: a secret may come in two messages.
    """
    tipo, said = _kind(text)
    split = tipo is None and before and _split_secret(before, text)
    tipo = split or tipo
    if not tipo:
        return None
    if tipo == Tipo.CONTRASENA:
        return Riesgo(tipo, "Contraseña ••••", NOT_KEPT, ANSWERS[tipo], bool(split))
    if tipo == Tipo.TARJETA:
        return Riesgo(tipo, "Datos de tarjeta ••••", NOT_KEPT, ANSWERS[tipo], bool(split))
    return Riesgo(tipo, _shown(said), text, ANSWERS[tipo])
