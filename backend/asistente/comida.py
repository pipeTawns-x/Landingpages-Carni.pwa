"""Raw or undercooked meat: what Django says about it, whoever asks and whatever the model wrote.

A person who asks about eating meat raw or pink is answered here, with the safe temperatures. An
answer of the model that suggests it, for ground meat, chicken or pork, is replaced by this one.
"""

import re

from asistente import cocina
from asistente.texto import plain, words

ANSWER = (
    "Por tu salud, no comas carne cruda, a medio cocer ni rosada. Cocínala hasta que el centro "
    "llegue a:\n"
    "• Molida de res o cerdo: 71 °C.\n"
    "• Pollo: 74 °C.\n"
    "• Cortes enteros de res o cerdo: 63 °C y 3 minutos de reposo.\n"
    "Mídelo con un termómetro de cocina en la parte más gruesa."
)

# Said by who asks; in a recipe "crudo" or "sin cocer" only name the piece before it is cooked.
_ASKED_ONLY = (r"\b[ck]rud[oa]s?\b", r"\bsin (?:que (?:este|quede) )?(?:cocer|cocinar|cocid[oa])\b")
# Never good for any meat.
_RAW = (
    r"\b(?:medio|poco|semi|mal) ?coci[dn]\w*",
    r"\ba medio (?:cocer|cocinar|hacer)\b",
    r"\bros[ae]d\w*|\brosit[oa]s?\b",
    r"\b(?:centro|quede|queda|por dentro) rosa\b",
    r"\broj[oa]s? (?:al|en el|por) (?:centro|dentro)\b|\bpoco hech[oa]s?\b",
    r"\bcrud[oa]s? (?:por dentro|al centro|en el centro)\b",
    r"\b(?:tartar|carpaccio)\b",
)
# Fine for a whole cut of beef, not for ground meat, chicken or pork.
_MEDIUM = (
    r"\btermino (?:medio|rojo|ingles|tres cuartos)\b",
    r"\bvuelta y vuelta\b",
    r"\bsangrando\b",
)
# Who says it must not end up raw wants it cooked: "que no quede nada rosado".
_NOT_LEFT = (
    r"\b(?:no|sin|nunca|ni|evita\w*|jamas|deje\w* de|pierda\w*|desaparezca)\b"
    r"(?: (?:que|se|te|ya|nada|la|lo|el|de|debe\w*|pued\w+|qued\w+|dej\w+|comas?|comer\w*|"
    r"este[ns]?|estar|haya\w*|tenga\w*|verse|zonas?|partes?|centro|color|carne|alg[oa]|ningun\w*))*"
    r" (?=crud|ros[ae]|rosit|medio coci|poco coci|a medio|termino)\w+(?: medio| cocid\w+| cocer)?"
)
# Cooking it more when it is still pink is good advice: "si queda rosada, déjala un poco más".
_IF_STILL = (
    r"\bsi (?:aun |todavia |ves que )?(?:queda\w*|esta\w*|se ve\w*|sigue\w*) (?:un poco |algo )?"
    r"(?:ros[ae]d\w+|crud\w+),? (?=(?:dej|cocin|regres|vuelv|sigue|continu)\w*)"
)
# In the words of the model a raw piece named for hygiene is not a suggestion: the word "crud…"
# counts only when the sentence leaves, serves or eats it that way.
_LEFT_RAW = (
    r"\b(?:dej(?:a|ar|e|es|ala|alo|arla|arlo|arlas|arlos)|qued(?:a|an|ar|e|en)|sirv\w+|servir\w*|"
    r"com(?:e|es|en|er|a|as|an|erla|erlo|elo|ela)|disfrut\w+|prob(?:ar|arlo|arla)|esta bien|bueno|"
    r"rico|delicios[oa])"
    # Only small words in between: "deja marinar la carne cruda" is not leaving it raw.
    r"(?:,? (?:la|el|lo|las|los|al|carne|centro|por|dentro|un|poco|algo|asi|tal|cual|bien|aun))*"
    r",? crud[oa]s?\b"
)
_PORK = frozenset(("cerdo", "puerco", "chuleta", "chuletas", "carnitas"))
_DELICATE = cocina.GROUND | cocina.POULTRY | _PORK


def _any(patterns, text):
    return any(re.search(pattern, text) for pattern in patterns)


def _cooked_is_wanted_out(text):
    return re.sub(_IF_STILL, " ", re.sub(_NOT_LEFT, " ", plain(text)))


def delicate(product_names_and_categories):
    """True when any of these names ground meat, chicken or pork."""
    return any(set(words(name)) & _DELICATE for name in product_names_and_categories)


def asks_about_raw(text, about_delicate=False):
    """True when the message asks about eating meat raw, half cooked or pink."""
    simple = _cooked_is_wanted_out(text)
    if _any((*_ASKED_ONLY, *_RAW), simple):
        return True
    return _any(_MEDIUM, simple) and (about_delicate or delicate([simple]))


def suggests_raw(written):
    """True when the words of the model leave a delicate meat raw or pink."""
    simple = _cooked_is_wanted_out(written)
    suggestions = (*_RAW, *_MEDIUM, r"\b(?:medio|poco) crud\w+", _LEFT_RAW)
    return _any(suggestions, simple)
