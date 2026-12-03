"""A tiny HTML tree on top of stdlib ``html.parser``.

Only what the parsers need: descendants, attributes, classes, visible text, and
a couple of lookups. No XPath, no CSS selectors, no dependencies.

``html.parser`` is forgiving in the same way browsers are — it closes unclosed
``<td>``/``<tr>`` tags itself — which matters because VTOP's fragments are full
of them.
"""

from __future__ import annotations

from html.parser import HTMLParser

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
NON_VISIBLE = {"script", "style", "noscript", "template"}

# html.parser does not implement HTML's implied end tags, but browsers (and
# libxml2) do. VTOP relies on it heavily: `<td>a<td>b` must be two cells, not a
# cell containing another cell. Without this, a whole row collapses into one
# string — which is exactly how the dropped-courses table broke.
IMPLIED_CLOSE: dict[str, set[str]] = {
    "td": {"td", "th"},
    "th": {"td", "th"},
    "tr": {"td", "th", "tr"},
    "option": {"option"},
    "li": {"li"},
    "p": {"p"},
}


class Node:
    """One element. Text lives in ``.text``; children are elements only."""

    __slots__ = ("tag", "attrs", "children", "parent", "text")

    def __init__(self, tag: str = "", attrs: dict[str, str] | None = None, parent: "Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list[Node] = []
        self.parent = parent
        self.text = ""

    # -- attributes ----------------------------------------------------------
    def get(self, name: str, default: str | None = None) -> str | None:
        return self.attrs.get(name, default)

    @property
    def classes(self) -> set[str]:
        return set((self.attrs.get("class") or "").split())

    def has_class(self, name: str) -> bool:
        return name in (self.attrs.get("class") or "").split()

    # -- traversal -----------------------------------------------------------
    def iter_descendants(self):
        for child in self.children:
            yield child
            yield from child.iter_descendants()

    def find_all(self, *tags: str, class_: str | None = None, **attrs) -> list["Node"]:
        """Descendants matching any of ``tags`` (all tags when none given)."""
        wanted = set(tags)
        found: list[Node] = []
        for node in self.iter_descendants():
            if wanted and node.tag not in wanted:
                continue
            if class_ is not None and not node.has_class(class_):
                continue
            if attrs and any(node.attrs.get(key) != value for key, value in attrs.items()):
                continue
            found.append(node)
        return found

    def find(self, *tags: str, class_: str | None = None, **attrs) -> "Node | None":
        matches = self.find_all(*tags, class_=class_, **attrs)
        return matches[0] if matches else None

    def find_text(self, *tags: str, class_: str | None = None, **attrs) -> str:
        node = self.find(*tags, class_=class_, **attrs)
        return visible_text(node) if node is not None else ""

    def child_elements(self) -> list["Node"]:
        return self.children

    def ancestors(self):
        node = self.parent
        while node is not None:
            yield node
            node = node.parent

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<{self.tag} {self.attrs}>"


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        closers = IMPLIED_CLOSE.get(tag)
        if closers:
            while len(self.stack) > 1 and self.stack[-1].tag in closers:
                self.stack.pop()
        node = Node(tag, {name: (value if value is not None else "") for name, value in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)
        if tag not in VOID_TAGS:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, {name: (value if value is not None else "") for name, value in attrs}, self.stack[-1])
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag):
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        self.stack[-1].text += data


def parse(markup: str) -> Node:
    """Parse a fragment or full document into a tree."""
    builder = _Builder()
    builder.feed(markup or "")
    builder.close()
    return builder.root


def visible_text(node: Node | None) -> str:
    """Text of a node, skipping script/style, with whitespace collapsed."""
    if node is None:
        return ""
    parts: list[str] = []

    def walk(element: Node) -> None:
        if element.tag in NON_VISIBLE:
            return
        if element.text:
            parts.append(element.text)
        for child in element.children:
            walk(child)

    walk(node)
    return " ".join(" ".join(parts).split())


def direct_cells(row: Node) -> list[Node]:
    """``td``/``th`` children of a table row, in order."""
    return [child for child in row.children if child.tag in ("td", "th")]


def inside_thead(row: Node) -> bool:
    return row.parent is not None and row.parent.tag == "thead"
