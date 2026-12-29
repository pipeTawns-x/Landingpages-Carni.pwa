"""One way of reading what a person writes, for the rules and for the search."""

import re
import unicodedata

# Characters that are not seen and are used to split a word so a rule does not find it.
_HIDDEN = re.compile(r"[\x00-\x08\x0b-\x1f\x7f\u00ad\u200b-\u200f\u2028-\u202f\u2060-\u206f\ufeff]")


def visible(text):
    """The text without hidden characters, in its standard form (NFKC), spaces collapsed."""
    return " ".join(_HIDDEN.sub("", unicodedata.normalize("NFKC", text)).split())


# Letters of other alphabets that look like ours: "іgnоrа" written with Cyrillic reads "ignora".
_LOOKALIKES = str.maketrans(
    "аАеЕоОрРсСуУхХіІѕЅјЈкКмМтТнНвВαΑεΕοΟρΡιΙνκΚτΤ",
    "aAeEoOpPcCyYxXiIsSjJkKmMtTnNbBaAeEoOpPiIvkKtT",
)
# One word written letter by letter, always with the same thing in between: "i g n o r a".
_SPELLED = re.compile(r"(?<![^\W_])[^\W\d_]([ .\-_])(?:[^\W\d_]\1)+[^\W\d_](?![^\W_])")


def as_read(text):
    """`visible`, with look-alike letters as ours and spelled-out words together, for the rules."""
    text = _HIDDEN.sub("", unicodedata.normalize("NFKC", text)).translate(_LOOKALIKES)
    return visible(_SPELLED.sub(lambda spelled: spelled[0].replace(spelled[1], ""), text))


def plain(text):
    """Lowercase and without accents: "¿Dónde están?" reads "¿donde estan?"."""
    decomposed = unicodedata.normalize("NFD", visible(text).lower())
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn")


def words(text):
    return re.findall(r"[a-z0-9]+", plain(text))


def joined(things, last):
    """The things as a sentence says them: «a, b y c», where `last` is the word before the end."""
    return f" {last} ".join(filter(None, (", ".join(things[:-1]), *things[-1:])))
