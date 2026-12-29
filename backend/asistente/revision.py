"""What is checked of the words of the model before a person reads them.

A sentence goes when it says a price, a temperature or a cooking time the server did not send,
a discount, a link, a phone or another store, or guesses what somebody bought. HTML and the
model's reasoning are removed.
"""

import re
from decimal import Decimal, InvalidOperation

from asistente.texto import plain, visible

MAX_LENGTH = 1200
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_PRICES = (
    rf"(?:\$|mxn|usd)\s*{_NUMBER}",
    rf"{_NUMBER}\s*(?:pesos?|mxn|varos|dolar(?:es)?|usd|\$)",
    rf"{_NUMBER}\s*(?:el kilo|por kilo|/\s*kg|el kg|por kg|la pieza|por pieza|cada (?:uno|una))",
    # "cuesta 77", with no sign: minutes and degrees are not money.
    rf"\b(?:cuesta|cuestan|vale|valen|precio(?: es| de)?)\s*:?\s*(?:solo |de )?{_NUMBER}"
    r"(?![\d.,]|\s*(?:minutos?|min\b|horas?|kg|kilos?|personas?|grados|°))",
)
_NEVER = (
    # A link: ours are the cards of the products, so the sentence goes.
    r"https?://|www\.|\b[\w-]+\.(?:com|mx|net|org|example|io|app|shop)\b",
    # A price written in words.
    r"\b(?:un|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|quince|veinte|"
    r"treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|\w+cientos|quinientos|"
    r"mil)\b(?: y \w+)? (?:pesos?|dolar(?:es)?|varos)\b",
    r"\bdescuentos?\b|\brebaja\w*|\bgratis\b|\b2x1\b|\d\s*%\s*(?:de )?(?:descuento|menos)",
    r"\botr[oa]s? (?:carniceri|tienda|negocio|local)\w*|\bsupermercado|\bwalmart|\bcostco|"
    r"\bsoriana|\bchedraui",
    r"\d(?:[\s.\-]?\d){7,}",  # a phone or an account number
    # What is on sale is said by the store (`asistente.cocina`), never guessed here.
    r"\bno (?:l[oa]s? )?(?:tenemos|vendemos|manejamos|ofrecemos|contamos con|hay)\b",
)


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


def _may_say(sentence, allowed, degrees):
    if not _cooking_is_ours(sentence.lower(), degrees):
        return False
    simple = plain(sentence)
    if re.search(_SOMEBODY_BOUGHT, visible(sentence).lower()):
        return False
    if any(re.search(pattern, simple) for pattern in _NEVER):
        return False
    return all(
        _price_is_ours(found, allowed)
        for pattern in _PRICES
        for found in re.findall(pattern, simple)
    )


# Our answers are in Spanish: these words say the model is thinking out loud.
_THINKING_ALOUD = r"\b(?:the|user|okay|let me|i need|should|wait)\b"


def _without_markup(text):
    text = re.sub(r"<think>.*?(?:</think>|$)", "", text, flags=re.S)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)  # a markdown link keeps its words
    return re.sub(r"<[^>]*>|[<>*#`]", "", text)


def revisada(text, allowed_prices, allowed_degrees=frozenset()):
    """The sentences of `text` that may be shown, or "" when none."""
    if len(re.findall(_THINKING_ALOUD, text.lower())) >= 3:
        return ""
    lines = []
    number = 0
    for line in _without_markup(text).splitlines():
        line = visible(line)
        step = re.match(_STEP, line)
        sentences = re.split(r"(?<=[.!?])\s+", line[step.end() :] if step else line)
        kept = [
            s
            for s in sentences
            if re.search(r"[^\W\d]", s) and _may_say(s, allowed_prices, allowed_degrees)
        ]
        if not kept:
            continue
        said = " ".join(kept)
        if step:
            # A step that was removed leaves no hole in the count.
            number = 1 if step[1] == "1" else number + 1
            said = f"{number}. {said}"
        lines.append(said)
    return "\n".join(lines)[:MAX_LENGTH]
