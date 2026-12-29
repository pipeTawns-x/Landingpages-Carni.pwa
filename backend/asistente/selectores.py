"""A small selector finder over `html.parser`: tag, class, attribute and descendant.

It is all the store reader needs, so there is no HTML library to install. A selector is compounds
separated by spaces (`section[data-ficha] p.ficha__precio`); each compound is a tag, classes and
attributes (`[name]` or `[name="value"]`, the value without spaces).
"""

import re
from html.parser import HTMLParser

# Elements that never have content, so they never wait for an end tag.
VOID = frozenset(
    [
        "area",
        "base",
        "br",
        "col",
        "embed",
        "hr",
        "img",
        "input",
        "link",
        "meta",
        "source",
        "track",
        "use",
        "wbr",
    ]
)
# Elements whose text is code, not words of the page.
NOT_TEXT = frozenset(("script", "style", "template"))
_PART = re.compile(r"""^([a-zA-Z][\w-]*)|\.([\w-]+)|\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]""")


class Node:
    def __init__(self, tag, attrs=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []  # nodes and pieces of text, in the order of the page

    # Walked with a list and not by recursion: a page may nest its elements without end.
    def descendants(self):
        waiting = self.children[::-1]
        while waiting:
            child = waiting.pop()
            if isinstance(child, Node):
                yield child
                waiting.extend(reversed(child.children))

    def _pieces(self):
        waiting = self.children[::-1]
        while waiting:
            child = waiting.pop()
            if isinstance(child, str):
                yield child
            elif child.tag not in NOT_TEXT:
                waiting.extend(reversed(child.children))

    def text(self):
        """Every word inside, with the spaces collapsed."""
        return " ".join("".join(self._pieces()).split())

    def own_text(self):
        """The words written straight in this element, without those of its children."""
        return " ".join("".join(c for c in self.children if isinstance(c, str)).split())

    def select(self, selector):
        """The nodes inside that match `selector`, in the order of the page, none repeated."""
        found = [self]
        for compound in selector.split():
            wanted = _compound(compound)
            seen, matches = set(), []
            for node in found:
                for candidate in node.descendants():
                    if id(candidate) not in seen and _matches(candidate, *wanted):
                        seen.add(id(candidate))
                        matches.append(candidate)
            found = matches
        return found

    def first(self, selector):
        matches = self.select(selector)
        return matches[0] if matches else None


def _compound(text):
    tag, classes, attrs = None, set(), []
    position = 0
    while position < len(text):
        part = _PART.match(text, position) if position == 0 else _PART.search(text, position)
        if part is None or part.start() != position:
            raise ValueError(f"Selector not understood: {text!r}")
        name, css_class, attr, value = part.groups()
        if name:
            tag = name.lower()
        elif css_class:
            classes.add(css_class)
        else:
            attrs.append((attr, value))
        position = part.end()
    return tag, classes, attrs


def _matches(node, tag, classes, attrs):
    if tag and node.tag != tag:
        return False
    if not classes <= set((node.attrs.get("class") or "").split()):
        return False
    return all(
        name in node.attrs and (value is None or node.attrs[name] == value) for name, value in attrs
    )


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("")
        self.open = [self.root]

    def handle_starttag(self, tag, attrs):
        node = Node(tag, {name: value or "" for name, value in attrs})
        self.open[-1].children.append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {name: value or "" for name, value in attrs})
        self.open[-1].children.append(node)

    def handle_endtag(self, tag):
        # Close up to the matching element; an end tag nobody opened is ignored.
        for depth in range(len(self.open) - 1, 0, -1):
            if self.open[depth].tag == tag:
                del self.open[depth:]
                return

    def handle_data(self, data):
        self.open[-1].children.append(data)


def parse(html):
    """The tree of a page."""
    tree = _Tree()
    tree.feed(html)
    tree.close()
    return tree.root
