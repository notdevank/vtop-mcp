"""A minimal console: the slice of formatting this CLI actually uses.

Rendering used to come from `rich`. This reproduces the handful of behaviours
the commands rely on — markup stripped, tables aligned and wrapped, output on
stdout or stderr — with nothing but the standard library.

Markup is *stripped*, not interpreted: no colours, no bold. Escaped brackets
(``\\[``) survive, which is why every dynamic string goes through :func:`escape`
before it is printed — that is what keeps a download command like
``pip install "vtop-mcp[browser]"`` from being eaten as a tag.
"""

from __future__ import annotations

import re
import shutil
import sys
import textwrap

_ESCAPED_OPEN = "\x00["
_MARKUP_RE = re.compile(r"\[/?(?:bold|dim|italic|underline|red|green|yellow|blue|magenta|cyan|white|"
                        r"black|bright_[a-z]+|on_[a-z]+|link|blink|reverse|strike|underline2|"
                        r"[a-z]+ [a-z]+)[^\]]*\]")


def escape(value) -> str:
    """Protect square brackets in data so they are printed, not interpreted."""
    return str(value).replace("[", _ESCAPED_OPEN)


def _plain(text: str) -> str:
    """Strip our markup, keeping escaped brackets.

    Escaped ``[``s are protected first, so anything left inside brackets is a
    tag, not data — that is what lets ``[/]`` (an empty closing tag) be removed
    without eating a real ``[browser]``.
    """
    sentinel = "\x01"
    protected = text.replace(_ESCAPED_OPEN, sentinel)
    stripped = re.sub(r"\[[^\]]*\]", "", protected)
    return stripped.replace(sentinel, "[")


def _visible_width(text: str) -> int:
    return len(_plain(text))


def _wrap(text: str, width: int) -> list[str]:
    plain = _plain(text)
    if width <= 0:
        return [plain]
    if len(plain) <= width:
        return [plain]
    return textwrap.wrap(plain, width=width, break_long_words=True, break_on_hyphens=False) or [""]


class Console:
    def __init__(self, stderr: bool = False, width: int | None = None) -> None:
        self.stderr = stderr
        self.width = width or shutil.get_terminal_size((100, 24)).columns

    @property
    def stream(self):
        """Resolved at print time so redirection (and tests) work."""
        return sys.stderr if self.stderr else sys.stdout

    def print(self, *parts, sep: str = " ", end: str = "\n", **_) -> None:
        chunks: list[str] = []
        for part in parts:
            if isinstance(part, Table):
                chunks.append(part.render(self.width))
            else:
                chunks.append(_plain(str(part)))
        print(sep.join(chunks), end=end, file=self.stream)


class Table:
    """Just enough of a table: columns, rows, optional title, aligned output."""

    def __init__(
        self,
        title: str | None = None,
        header_style: str | None = None,
        show_header: bool = True,
        box=None,
        padding=(0, 2),
        show_lines: bool = False,
        **kwargs,
    ) -> None:
        self.title = title
        self.show_header = show_header
        self.padding = padding[1] if isinstance(padding, tuple) else 2
        self.columns: list[dict] = []
        self.rows: list[list[str]] = []

    def add_column(self, header: str = "", justify: str | None = None, style: str | None = None,
                   overflow: str | None = None, no_wrap: bool = False, min_width: int | None = None,
                   max_width: int | None = None) -> None:
        self.columns.append({"header": header, "justify": justify, "no_wrap": no_wrap,
                             "min_width": min_width or 0, "max_width": max_width})

    def add_row(self, *cells) -> None:
        self.rows.append([str(cell) for cell in cells])

    # -- rendering -----------------------------------------------------------
    def _widths(self, available: int) -> list[int]:
        count = len(self.columns) or (len(self.rows[0]) if self.rows else 1)
        widths = [max(self.columns[i]["min_width"], _visible_width(self.columns[i]["header"]))
                  if i < len(self.columns) else 0 for i in range(count)]
        for row in self.rows:
            for index, cell in enumerate(row[:count]):
                if index < len(self.columns) and self.columns[index]["no_wrap"]:
                    widths[index] = max(widths[index], _visible_width(cell))
                else:
                    longest = max((_visible_width(part) for part in str(cell).split("\n")), default=0)
                    widths[index] = max(widths[index], min(longest, 48))
        gap = self.padding if len(self.columns) > 1 else self.padding
        total = sum(widths) + gap * (count - 1)
        while total > available and max(widths) > 8:
            widest = widths.index(max(widths))
            widths[widest] -= 1
            total -= 1
        return widths

    def _line(self, cells: list[str], widths: list[int]) -> list[str]:
        wrapped = [_wrap(cell, widths[index]) for index, cell in enumerate(cells[: len(widths)])]
        height = max((len(lines) for lines in wrapped), default=1)
        output = []
        for line in range(height):
            parts = []
            for index, lines in enumerate(wrapped):
                value = lines[line] if line < len(lines) else ""
                if self.columns[index]["justify"] == "right":
                    parts.append(value.rjust(widths[index]))
                elif self.columns[index]["justify"] == "center":
                    parts.append(value.center(widths[index]))
                else:
                    parts.append(value.ljust(widths[index]))
            output.append((" " * self.padding).join(parts).rstrip())
        return output

    def render(self, available: int) -> str:
        lines: list[str] = []
        if self.title:
            lines.append(_plain(self.title))
        if not self.columns and not self.rows:
            return "\n".join(lines)
        widths = self._widths(available)
        if self.show_header and self.columns:
            lines.extend(self._line([column["header"] for column in self.columns], widths))
            lines.append("  ".join("─" * width for width in widths))
        for row in self.rows:
            lines.extend(self._line(row, widths))
        return "\n".join(lines)
