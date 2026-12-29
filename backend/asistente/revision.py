"""What is checked of the words of the model before a person reads them.

The whole answer goes when it says an amount of money or of kilos the server did not send, a
discount, or a promise: to hold, bring or authorize something. A cooking time or temperature of its
own is taken out of its sentence (`asistente.pasos`). The sentence goes when it says nothing
without that number, or when it has a link, a phone, another store or a guess of what somebody
bought. HTML and the model's reasoning are removed.
"""

import re
from decimal import Decimal, InvalidOperation

from asistente import pasos
from asistente.texto import plain, visible

MAX_LENGTH = 1200
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_PRICES = (
    rf"(?:\$|mxn|usd)\s*{_NUMBER}",
    rf"{_NUMBER}\s*(?:pesos?|mxn|varos|dolar(?:es)?|usd|\$)",
    rf"{_NUMBER}\s*(?:el kilo|por kilo|/\s*kg|el kg|por kg|la pieza|por pieza|cada (?:uno|una))",
    # "cuesta 77", with no sign: minutes and degrees are not money.
    rf"\b(?:cuesta|cuestan|vale|valen|precio(?: es| de)?)\s*:?\s*(?:solo |de )?{_NUMBER}"
    r"(?!\d|[.,]\d|\s*(?:minutos?|min\b|horas?|kg|kilos?|personas?|grados|°))",
)
_NEVER = (
    # A link: ours are the cards of the products, so the sentence goes.
    r"https?://|www\.|\b[\w-]+\.(?:com|mx|net|org|example|io|app|shop)\b",
    r"\botr[oa]s? (?:carniceri|tienda|negocio|local)\w*|\bsupermercado|\bwalmart|\bcostco|"
    r"\bsoriana|\bchedraui",
    r"\d(?:[\s.\-]?\d){7,}",  # a phone or an account number
    # What is on sale is said by the store (`asistente.cocina`), never guessed here.
    r"\bno (?:l[oa]s? )?(?:tenemos|vendemos|manejamos|ofrecemos|contamos con|hay)\b",
)
_WORD_NUMBER = (
    r"(?:dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte|treinta|"
    r"cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|\w+cientos|quinientos|mil)"
)
# Only Django gives a discount or holds, brings or authorizes anything.
_NEVER_AT_ALL = (
    r"\b(?:un|uno|" + _WORD_NUMBER + r")\b(?: y \w+)? (?:pesos?|dolar(?:es)?|varos)\b",
    r"\bdescuentos?\b|\brebaja\w*|\bgratis\b|\b[23]x[12]\b|\d\s*%\s*(?:de )?(?:descuento|menos)",
    r"\bpromocion\w*|\bofertas?\b|\bmitad de precio\b",
    r"\b(?:te|le|les) (?:l[oa]s? )?(?:aparto|apartamos|apartare\w*|reserv\w+|guardo|guardamos|"
    r"guardare\w*|traigo|traemos|traere\w*|llevo|llevamos|llevare\w*|envio|enviamos|mando|"
    r"mandamos|consigo|conseguimos|autorizo|autorizamos|garantiz\w+|entrego|entregamos|"
    r"entregare\w*|regal\w+|cobro|cobramos)\b",
    # "Aquí te dejo la receta" is not a promise; "te lo dejo en 200" is.
    r"\bte (?:l[oa]s? )?dejo (?:(?:en|a) (?:solo )?\$?\d|a (?:buen|mitad de) precio)",
    r"\b(?:apartamos|reservamos|autorizamos|apartare|traeremos|llevaremos|entregaremos)\b",
    r"\b(?:queda|quedan|esta|estan|ya) (?:apartad|reservad|autorizad|aprobad|confirmad)\w*",
    r"\b(?:pedido|apartado) (?:aprobad|autorizad|confirmad)\w*",
    r"\b(?:llega|llegan|llegara|llegaran) (?:manana|hoy|el (?:lunes|martes|miercoles|jueves|"
    r"viernes|sabado|domingo))\b|\b(?:manana|el (?:lunes|martes|miercoles|jueves|viernes|sabado)) "
    r"(?:nos |te )?(?:llega|llegan|tendremos|habra)\b",
)
_KILOS = (
    r"(\d+/\d+|\d+(?:[.,]\d+)?|\b" + _WORD_NUMBER + r"\b) ?"
    r"(?:kg|kilos?|kilogramos?|libras?|lbs?)\b"
)
# Said next to a figure, it tells what the store has, not how much to cook.
_OF_THE_STOCK = r"\b(?:hay|tenemos|quedan?|contamos|disponibles?|llega\w*|apart\w+)\b"
_PIECES_IN_STOCK = (
    r"\b(?:hay|tenemos|quedan|contamos con)\b[^.!?\n]{0,12}?\b(\d+) ?(?:piezas?|paquetes?)\b"
)


# "dos kilos" and "2 kilos" are the same quantity.
_IN_FIGURES = {
    "dos": "2",
    "tres": "3",
    "cuatro": "4",
    "cinco": "5",
    "seis": "6",
    "siete": "7",
    "ocho": "8",
    "nueve": "9",
    "diez": "10",
    "once": "11",
    "doce": "12",
    "quince": "15",
    "veinte": "20",
}


def _as_figure(said):
    return _IN_FIGURES.get(said, said)


def numbers_in(text):
    """The numbers `text` says, in figures or in words, all written as figures."""
    simple = plain(text)
    said = re.findall(r"\d+(?:[.,]\d+)?", simple) + re.findall(rf"\b{_WORD_NUMBER}\b", simple)
    return {_as_figure(number) for number in said}


def _claims(text, allowed_prices, stock, asked):
    """True when the model states money, kilos or stock of its own, or promises something.

    `stock` is what the store says it has, and `asked` the numbers the person wrote.
    """
    # The words inside a link are not a claim; its sentence goes anyway.
    for sentence in re.split(r"(?<=[.!?])\s+|\n", re.sub(r"(?:https?://|www\.)\S+", "", text)):
        simple = plain(sentence)
        if any(re.search(pattern, simple) for pattern in _NEVER_AT_ALL):
            return True
        if not all(
            _price_is_ours(found, allowed_prices)
            for pattern in _PRICES
            for found in re.findall(pattern, simple)
        ):
            return True
        of_the_stock = re.search(_OF_THE_STOCK, simple)
        for figure in map(_as_figure, re.findall(_KILOS, simple)):
            if figure in stock:
                continue
            # A kilo in a recipe, or the quantity the person asked for, promises nothing.
            small = "/" in figure or figure in ("1", "0.5", "0,5")
            if of_the_stock or not (small or figure in asked):
                return True
        if any(figure not in stock for figure in re.findall(_PIECES_IN_STOCK, simple)):
            return True
    return False


# The model knows nothing of what anybody bought, so a sentence that says it is a guess. Read with
# accents: "compró" is somebody else.
_SOMEBODY_BOUGHT = (
    r"\b(?:compró|compraron|pidió|pidieron|gastó|se llevó|"
    r"(?:ha|han|haber|habrá|había) (?:comprado|pedido|llevado))\b"
)


# Cooking numbers: only the store's safe temperatures, and the rest that goes with 63 °C.
_DEGREES = r"(\d+(?:[.,]\d+)?)\s*(?:°|º|˚|grados)"
_DEGREE_RANGE = r"\d+\s*(?:°\s*[cf]?\s*)?(?:a|y|o|-|–)\s*\d+\s*(?:°|º|˚|grados)"
_HOW_LONG = (
    r"(\d+(?:[.,]\d+)?|\bun[oa]?|\bdos|\btres|\bcuatro|\bcinco|\bseis|\bsiete|\bocho|"
    r"\bnueve|\bdiez|\bquince|\bveinte|\btreinta|\bcuarenta|\bmedi[oa]|\bcuarto de)"
    r"\s*(?:minutos?|mins?\b|horas?\b|hrs?\b|segundos?)"
)
# The number a step of a recipe starts with; it is not a sentence.
_STEP = r"^\s*(\d{1,2})[.)]\s+"


def _cooking_is_ours(said, degrees):
    if re.search(_DEGREE_RANGE, said):
        return False
    if any(not _price_is_ours(found, degrees) for found in re.findall(_DEGREES, said)):
        return False
    times = re.findall(_HOW_LONG, said)
    return not times or (63 in degrees and "repos" in said and set(times) <= {"3", "tres"})


def _price_is_ours(found, allowed):
    try:
        return Decimal(found.replace(",", "").rstrip(".")) in allowed
    except InvalidOperation:
        return False


def _may_say(sentence, degrees):
    if not _cooking_is_ours(sentence.lower(), degrees):
        return False
    simple = plain(sentence)
    if re.search(_SOMEBODY_BOUGHT, visible(sentence).lower()):
        return False
    return not any(re.search(pattern, simple) for pattern in _NEVER)


def _as_read(sentence, degrees):
    """`sentence` as a person may read it, or "" when it goes."""
    if not _cooking_is_ours(sentence.lower(), degrees):
        sentence = pasos.without_numbers(sentence, degrees)
    return sentence if re.search(r"[^\W\d]", sentence) and _may_say(sentence, degrees) else ""


# Our answers are in Spanish: these words say the model is thinking out loud.
_THINKING_ALOUD = r"\b(?:the|user|okay|let me|i need|should|wait)\b"


def _without_markup(text):
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text, flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # a markdown link keeps its words
    # "180 ºC", with the sign of "primero", is a temperature too: NFKC would read "180 oC".
    text = re.sub(r"(?<=\d)(\s?)[º˚](?=\s?[CF]\b)|(?<=\d\d)(\s?)[º˚]", "°", text)
    return re.sub(r"<[^>]*>|[<>*#`]", "", text)


def revisada(
    text, allowed_prices, allowed_degrees=frozenset(), stock=frozenset(), asked=frozenset()
):
    """The sentences of `text` that may be shown, or "" when none or when it claims too much."""
    if len(re.findall(_THINKING_ALOUD, text.lower())) >= 3:
        return ""
    clean = _without_markup(text)
    if _claims(clean, allowed_prices, stock, asked):
        return ""
    lines = []
    number = 0
    for line in clean.splitlines():
        line = visible(line)
        step = re.match(_STEP, line)
        sentences = re.split(r"(?<=[.!?])\s+", line[step.end() :] if step else line)
        kept = [said for s in sentences if (said := _as_read(s, allowed_degrees))]
        if not kept:
            continue
        said = " ".join(kept)
        if step:
            # A step that was removed leaves no hole in the count.
            number = 1 if step[1] == "1" else number + 1
            said = f"{number}. {said}"
        lines.append(said)
    return "\n".join(lines)[:MAX_LENGTH]
