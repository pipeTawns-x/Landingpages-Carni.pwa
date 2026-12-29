"""The cooking numbers of the model, taken out of a step that keeps the rest of its words.

"Hornea la pechuga a 180 °C por 45 minutos" reads "Hornea la pechuga". Only a time and the heat of
an oven or a pan are taken out. The temperature of the meat, or a sentence that says nothing
without its number ("no más de 5 minutos"), stays as it was, and `asistente.revision` removes it.
"""

import re

from asistente.texto import plain

_ONE = (
    r"(?:\d+(?:[.,]\d+)?|un cuarto de|un[oa]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|"
    r"quince|veinte|treinta|cuarenta|medi[oa])"
)
_UP_TO = r"\s*(?:a|o|y|-|–)\s*"
_ABOUT = r"(?:(?:unos|unas|otros|otras|aproximadamente|alrededor de|cerca de|al menos)\s+)*"
_TIME = re.compile(
    rf"(?P<word>\w+),?\s+(?P<by>(?:durante|por)\s+)?(?:entre\s+|de\s+)?{_ABOUT}"
    rf"(?P<amount>{_ONE}(?:{_UP_TO}{_ONE})?)\s*(?:minutos?|mins?|horas?|hrs?|segundos?)\b"
    r"(?:\s+y\s+media)?(?:\s+(?:más o menos|más|aproximadamente))?"
    r"(?P<sides>\s+(?:por|de|en|a)\s+(?:cada\s+)?lados?\b)?(?P<until>\s+o\s+(?=hasta\b))?",
    re.IGNORECASE,
)
# Three figures: an oven or a pan. The centre of the meat never gets there.
_HEAT = re.compile(
    r"(?P<word>\w+)\s+(?:a|de)\s+(?:unos\s+|(?:una\s+)?temperatura de\s+)?"
    rf"(?:\d+\s*(?:°\s*C?)?{_UP_TO})?\d{{3}}\s*(?:°|grados)\s*(?:C\b|cent[ií]grados|celsius)?"
    r"(?!\s*(?:F\b|fahrenheit))(?:\s*\(\s*\d+\s*°\s*F\s*\))?",
    re.IGNORECASE,
)
_REACHES = re.compile(r"(?:lleg|llegu|alcan|marc|marqu|sub)\w*")
# "con 3 minutos basta", "tarda 45 minutos": the time is what the sentence is about.
_HOLDS_THE_TIME = frozenset(
    [
        "a",
        "al",
        "con",
        "de",
        "del",
        "despues",
        "durante",
        "el",
        "en",
        "es",
        "la",
        "las",
        "los",
        "menos",
        "mas",
        "necesita",
        "necesitan",
        "o",
        "por",
        "primeros",
        "que",
        "requiere",
        "requieren",
        "son",
        "tarda",
        "tardan",
        "toma",
        "toman",
        "tras",
        "ultimos",
        "y",
    ]
)
_NEEDS_ITS_NUMBER = re.compile(rf"\b(?:no|nunca|ni|mas de|menos de|maximo|minimo|cada {_ONE})\b")
_HANGS = re.compile(r"\b(?:a|al|con|de|del|el|en|hasta|la|las|los|o|por|que|un|una|y)\W*$")


def without_numbers(sentence, degrees):
    """`sentence` without the times and the heat of the model; the same when it needs them.

    `degrees` are the safe temperatures of the store: the rest that goes with 63 °C stays.
    """
    if _NEEDS_ITS_NUMBER.search(plain(sentence)):
        return sentence

    def heat(found):
        return found[0] if _REACHES.fullmatch(plain(found["word"])) else found["word"]

    def time(found):
        word = plain(found["word"])
        ours = (
            63 in degrees and word.startswith("repos") and plain(found["amount"]) in ("3", "tres")
        )
        if ours or (not found["by"] and word in _HOLDS_THE_TIME):
            return found[0]
        sides = " por los dos lados" if found["sides"] else ""
        return found["word"] + sides + (" " if found["until"] else "")

    left = _TIME.sub(time, _HEAT.sub(heat, sentence))
    if left == sentence or len(left.split()) < 2 or _HANGS.search(plain(left)):
        return sentence
    return left
