"""What the store says about cooking: the safe temperature of each cut and what it does not sell.

The model writes recipes; the numbers of a recipe and what is on sale are decided here.
"""

from asistente.texto import joined, words

REST = " al centro y 3 minutos de reposo"
_POULTRY = frozenset(
    ["pollo", "pechuga", "pechugas", "muslo", "muslos", "alita", "alitas", "alas", "pavo"]
)
_GROUND = frozenset(
    [
        "molida",
        "molido",
        "picada",
        "hamburguesa",
        "hamburguesas",
        "chorizo",
        "longaniza",
        "salchicha",
        "chistorra",
        "rellena",
        "albondigas",
        # Organ meat needs the same heat.
        "higado",
        "tripa",
        "tripas",
    ]
)
_WHOLE = frozenset(
    [
        "res",
        "cerdo",
        "ribeye",
        "rib",
        "arrachera",
        "bistec",
        "tbone",
        "bone",
        "sirloin",
        "york",
        "costilla",
        "costillas",
        "lomo",
        "chuleta",
        "chuletas",
        "filete",
        "cecina",
        "diezmillo",
        "aguja",
        "suadero",
    ]
)
_WHOLE_CATEGORIES = frozenset(("res", "cerdo", "carnes-rojas", "cortes-especiales"))
# Names of steaks written together: "Rib Eye" is "ribeye".
_STEAKS = (
    "ribeye",
    "tbone",
    "newyork",
    "porterhouse",
    "tomahawk",
    "sirloin",
    "filetemignon",
    "flanksteak",
    "arrachera",
)
_STEAK = (
    "la pieza entera, nunca en tiras; sal y pimienta; sartén o asador muy caliente para sellarla "
    "por los dos lados; luego fuego medio; se rebana hasta el final"
)
_PATTY = "en tortitas o desmenuzada, a fuego medio, hasta que no quede nada rosado"
_CHICKEN = "a fuego medio, hasta que el jugo salga claro"

# Kitchen things a person may ask for along with a cut. Salt, pepper and oil are left out: they
# are in every kitchen and saying it every time would be noise.
_INGREDIENTS = {
    word: name
    for name, forms in {
        "romero": "romero",
        "tomillo": "tomillo",
        "orégano": "oregano",
        "laurel": "laurel",
        "perejil": "perejil",
        "cilantro": "cilantro",
        "albahaca": "albahaca",
        "ajo": "ajo ajos",
        "cebolla": "cebolla cebollas",
        "limón": "limon limones",
        "chile": "chile chiles",
        "mantequilla": "mantequilla",
        "queso": "queso",
        "vino": "vino",
        "cerveza": "cerveza",
        "mostaza": "mostaza",
        "miel": "miel",
        "salsa": "salsa salsas",
        "papas": "papa papas",
        "verduras": "verdura verduras",
        "champiñones": "champinon champinones",
        "arroz": "arroz",
        "aguacate": "aguacate aguacates",
        "tortillas": "tortilla tortillas",
        "carbón": "carbon",
    }.items()
    for word in forms.split()
}


def temperature(product):
    """(degrees, words) of the safe cooking of `product`, or None when it is not one cut."""
    said = set(words(f"{product.name} {product.category.name}"))
    if said & {"paquete", "paquetes", "camiseta"}:
        return None
    if said & _POULTRY:
        return 74, "74 °C al centro"
    if said & _GROUND:
        return 71, "71 °C al centro"
    if said & _WHOLE or product.category.slug in _WHOLE_CATEGORIES:
        return 63, f"63 °C{REST}"
    return None


def method(product):
    """How the store says `product` is cooked, or "" for a cut it says nothing about."""
    said = set(words(product.name))
    if said & {"molida", "molido"}:
        return _PATTY
    if said & {"pechuga", "muslo", "alas"}:
        return _CHICKEN
    return _STEAK if any(steak in "".join(words(product.name)) for steak in _STEAKS) else ""


def not_sold(text, names_on_sale):
    """The kitchen things the message asks for that no product on sale is called."""
    sold = {word for name in names_on_sale for word in words(name)}
    asked = [_INGREDIENTS[w] for w in words(text) if w in _INGREDIENTS and w not in sold]
    return list(dict.fromkeys(asked))


def names_an_ingredient(text):
    return any(w in _INGREDIENTS for w in words(text))


def note_of(things):
    """«No vendemos romero ni ajo.», or "" when there is nothing to say."""
    return f"No vendemos {joined(things, 'ni')}." if things else ""
