"""Pasa LaTeX a texto y localiza sus citas. No ejecuta nada ni expande macros propias."""

import re
import unicodedata
from dataclasses import dataclass, field

from rigor.adapters.documents.latex_source import Scanner
from rigor.domain.extraction.markers import find_cited_page
from rigor.domain.extraction.model import Anchor, CitationHint, ParagraphKind, RawParagraph
from rigor.domain.extraction.text import TextBuffer

TOKEN = re.compile(
    r"\\(?P<command>[A-Za-z@]+)\*?"
    r"|\\(?P<symbol>.)"
    r"|(?P<blank>\n[ \t]*\n\s*)"
    r"|(?P<math>\$\$?)"
    r"|(?P<sign>``|''|<<|>>|---?|~)"
    r"|(?P<cell>&)"
    r"|(?P<brace>[{}])"
    r"|(?P<text>[^\\\n$`'<>~&{}-]+|.)",
    re.DOTALL,
)
SIGNS = {"``": "“", "''": "”", "<<": "«", ">>": "»", "--": "–", "---": "—", "~": " "}
ACCENTS = {
    "`": "\u0300", "'": "\u0301", "^": "\u0302", "~": "\u0303", "=": "\u0304", "u": "\u0306",
    ".": "\u0307", '"': "\u0308", "r": "\u030a", "H": "\u030b", "v": "\u030c", "d": "\u0323",
    "c": "\u0327", "k": "\u0328", "b": "\u0331",
}  # fmt: skip
SYMBOLS = {",": " ", ";": " ", ":": " ", " ": " ", "\n": " ", "/": "", "-": "", "!": "", "@": ""}
LITERALS = {
    "ldots": "…", "dots": "…", "textellipsis": "…", "textendash": "–", "textemdash": "—",
    "guillemotleft": "«", "guillemotright": "»", "flqq": "«", "frqq": "»", "og": "«", "fg": "»",
    "textquotedblleft": "“", "textquotedblright": "”", "textquoteright": "’", "textquoteleft": "‘",
    "ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "o": "ø", "O": "Ø", "aa": "å",
    "AA": "Å", "l": "ł", "L": "Ł", "i": "i", "j": "j", "S": "§", "textdegree": "°",
    "textbackslash": "\\", "LaTeX": "LaTeX", "TeX": "TeX", "quad": " ", "qquad": " ",
    "newline": " ", "linebreak": " ", "space": " ",
}  # fmt: skip
SECTIONS = {
    "part", "chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph",
}  # fmt: skip
NOTES = {"footnote", "footnotetext", "endnote"}
QUOTING = {"enquote", "textquote", "blockquote"}
DROPPED_ARGUMENTS = {
    "label": 1, "ref": 1, "eqref": 1, "pageref": 1, "autoref": 1, "nameref": 1, "cref": 1,
    "Cref": 1, "vspace": 1, "hspace": 1, "includegraphics": 1, "usepackage": 1, "nocite": 1,
    "bibliography": 1, "bibliographystyle": 1, "addbibresource": 1, "pagestyle": 1,
    "thispagestyle": 1, "setlength": 2, "addtolength": 2, "setcounter": 2, "addtocounter": 2,
    "hypersetup": 1, "definecolor": 3, "color": 1, "textcolor": 1, "href": 1, "hyperlink": 1,
    "graphicspath": 1, "selectlanguage": 1, "foreignlanguage": 1, "multicolumn": 2, "multirow": 2,
    "write": 1, "special": 1, "directlua": 1, "ShellEscape": 1, "author": 1, "date": 1, "title": 1,
    "newtheorem": 2, "newenvironment": 3, "renewenvironment": 3, "newcommand": 2,
    "renewcommand": 2, "providecommand": 2, "DeclareRobustCommand": 2, "NewDocumentCommand": 3,
    "RenewDocumentCommand": 3, "cline": 1, "rule": 2, "resizebox": 2, "scalebox": 1,
}  # fmt: skip
PLAIN_DEFINITIONS = {"def", "edef", "gdef", "xdef"}
DISPLAY_MATH = {
    "equation", "align", "gather", "multline", "eqnarray", "displaymath", "math", "alignat",
    "flalign", "tikzpicture", "picture",
}  # fmt: skip
# Cuántos argumentos llevan antes del contenido.
TABLES = {"tabular": 1, "tabularx": 2, "longtable": 1, "tabulary": 2, "supertabular": 1}
OTHER_ENVIRONMENT_ARGUMENTS = {"minipage": 1, "multicols": 1, "wrapfigure": 2, "spacing": 1}
SINGLE_CITATIONS = {
    name
    for base in (
        "cite", "citep", "citet", "citealt", "citealp", "citeauthor", "citeyear", "citeyearpar",
        "parencite", "textcite", "autocite", "footcite", "footcitetext", "smartcite", "supercite",
        "fullcite", "footfullcite",
    )
    for name in (base, base.capitalize())
}  # fmt: skip
MULTIPLE_CITATIONS = {
    name
    for base in ("cites", "parencites", "textcites", "autocites", "footcites", "smartcites",
                 "supercites")
    for name in (base, base.capitalize())
}  # fmt: skip
PAGE_ONLY = re.compile(r"\d+(?:\s*-{1,2}\s*\d+)?")
CUSTOM_DEFINITION = re.compile(
    r"\\(?:(?:re)?newcommand|providecommand|DeclareRobustCommand|(?:New|Renew)DocumentCommand)"
    r"\*?\s*\{?\s*\\([A-Za-z@]+)|\\[egx]?def\s*\\([A-Za-z@]+)"
)
MAX_ACCENTED_LENGTH = 20
MAX_FORMULA_LENGTH = 20_000


@dataclass(slots=True)
class _Open:
    kind: ParagraphKind
    anchor: Anchor | None = None
    buffer: TextBuffer = field(default_factory=TextBuffer)
    hints: list[CitationHint] = field(default_factory=list)
    # Citas que solo escriben el nombre del autor, y suelen acompañar a otra con el año.
    author_only: list[CitationHint] = field(default_factory=list)


class LatexReader:
    def __init__(self, source: str) -> None:
        self._source = source
        self._scanner = Scanner(source)
        self._position = 0
        self._open = _Open(ParagraphKind.BODY)
        self._paragraphs: list[RawParagraph] = []
        self._notes: list[RawParagraph] = []
        self.commands: set[str] = set()

    def read(self) -> list[RawParagraph]:
        self._read_until(len(self._source))
        self._flush()
        return [*self._paragraphs, *self._notes]

    def _read_until(self, end: int) -> None:
        while self._position < end and (token := TOKEN.match(self._source, self._position)):
            self._position = token.end()
            self._read_token(token)
        self._position = max(self._position, end)

    def _read_token(self, token: re.Match[str]) -> None:
        match token.lastgroup:
            case "command":
                self.commands.add(token["command"])
                self._read_command(token["command"], token.start())
            case "symbol":
                self._read_symbol(token["symbol"])
            case "blank":
                self._flush()
            case "math":
                self._read_formula(token["math"], is_inline=token["math"] == "$")
            case "sign":
                self._append(SIGNS[token["sign"]])
            case "cell":
                self._break_cell()
            case "text":
                self._append(token["text"])

    def _read_command(self, name: str, start: int) -> None:
        match name:
            case _ if name in SINGLE_CITATIONS or name in MULTIPLE_CITATIONS:
                self._read_citation(name, start)
            case _ if name in LITERALS:
                self._append_literal(LITERALS[name])
            case _ if name in ACCENTS:
                self._read_accent(ACCENTS[name])
            case _ if name in SECTIONS:
                self._read_block(ParagraphKind.HEADING)
            case _ if name in NOTES:
                self._read_note()
            case _ if name in QUOTING:
                self._read_quote()
            case _ if name in PLAIN_DEFINITIONS:
                self._skip_definition()
            case "caption":
                self._read_block(ParagraphKind.BODY)
            case "par" | "item":
                self._flush()
            case "tabularnewline":
                self._break_cell()
            case "begin":
                self._begin_environment()
            case "end":
                self._end_environment()
            case _:
                self._skip_arguments(DROPPED_ARGUMENTS.get(name, 0))

    def _read_symbol(self, symbol: str) -> None:
        if symbol == "\\":
            self._skip_optional()
            self._break_cell()
        elif symbol in ACCENTS:
            self._read_accent(ACCENTS[symbol])
        elif symbol in "([":
            self._read_formula("\\)" if symbol == "(" else "\\]", is_inline=symbol == "(")
        else:
            self._append(SYMBOLS.get(symbol, symbol))

    def _read_formula(self, closing: str, *, is_inline: bool) -> None:
        limit = self._position + MAX_FORMULA_LENGTH
        end = self._source.find(closing, self._position, limit)
        while end > 0 and closing[0] == "$" and self._source[end - 1] == "\\":
            end = self._source.find(closing, end + 1, limit)
        if end < 0 or (is_inline and "\n\n" in self._source[self._position : end]):
            return
        if is_inline:
            formula = self._source[self._position : end]
            self._append(re.sub(r"\\[,;:! ]|[{}]", "", formula))
        self._position = end + len(closing)

    def _read_accent(self, accent: str) -> None:
        group = self._scanner.group(self._position)
        if group is None:
            start = self._scanner.skip_space(self._position)
            letter = re.compile(r"\\?[^\W\d_]").match(self._source, start)
            if letter is None:
                return
            group = letter.span()
            self._position = letter.end()
        elif group[1] - group[0] > MAX_ACCENTED_LENGTH:
            return
        else:
            self._position = group[1] + 1
        letters = self._source[slice(*group)].strip().removeprefix("\\")
        if letters:
            self._append(unicodedata.normalize("NFC", letters[0] + accent) + letters[1:])

    def _read_citation(self, name: str, start: int) -> None:
        keys: list[str] = []
        pages: list[str] = []
        while True:
            position = self._position
            notes: list[str] = []
            while (note := self._scanner.optional(position)) and len(notes) < 2:
                notes.append(self._source[slice(*note)])
                position = note[1] + 1
            group = self._scanner.group(position)
            if group is None:
                break
            self._position = group[1] + 1
            keys.extend(key.strip() for key in self._source[slice(*group)].split(","))
            if notes and (page := _read_page(notes[-1])):
                pages.append(page)
            if name not in MULTIPLE_CITATIONS:
                break
        keys = [key for key in dict.fromkeys(keys) if key]
        position = self._open.buffer.position
        if keys:
            self._append(self._source[start : self._position])
        span = self._open.buffer.span_from(position)
        if span is None:
            return
        hint = CitationHint(span=span, keys=tuple(keys), cited_page="; ".join(pages) or None)
        is_author_only = name.lower() == "citeauthor"
        (self._open.author_only if is_author_only else self._open.hints).append(hint)

    def _read_block(self, kind: ParagraphKind) -> None:
        self._skip_optional()
        group = self._scanner.group(self._position)
        if group is None:
            return
        self._flush()
        previous = self._open.kind
        self._open = _Open(kind)
        self._read_group(group)
        self._flush()
        self._open = _Open(previous)

    def _read_note(self) -> None:
        self._skip_optional()
        group = self._scanner.group(self._position)
        if group is None:
            return
        outer = self._open
        anchor = outer.anchor or Anchor(len(self._paragraphs), outer.buffer.position)
        self._open = _Open(ParagraphKind.FOOTNOTE, anchor)
        self._read_group(group)
        self._flush()
        self._open = outer

    def _read_quote(self) -> None:
        """En csquotes, el argumento opcional es la cita que acompaña al fragmento."""
        source = self._scanner.optional(self._position)
        if source:
            self._position = source[1] + 1
        group = self._scanner.group(self._position)
        if group is None:
            return
        self._append("“")
        self._read_group(group)
        self._append("”")
        if source:
            after = self._position
            self._append(" ")
            self._position = source[0]
            self._read_until(source[1])
            self._position = after

    def _read_group(self, group: tuple[int, int]) -> None:
        self._position = group[0]
        self._read_until(group[1])
        self._position = group[1] + 1

    def _begin_environment(self) -> None:
        name = self._read_name()
        base = name.rstrip("*")
        if base in DISPLAY_MATH:
            closing = f"\\end{{{name}}}"
            end = self._source.find(closing, self._position)
            self._position = end + len(closing) if end >= 0 else len(self._source)
            return
        self._flush()
        self._skip_arguments(TABLES.get(base) or OTHER_ENVIRONMENT_ARGUMENTS.get(base, 0))
        if base in TABLES:
            self._open = _Open(ParagraphKind.TABLE)

    def _end_environment(self) -> None:
        name = self._read_name()
        self._flush()
        if name.rstrip("*") in TABLES:
            self._open = _Open(ParagraphKind.BODY)

    def _read_name(self) -> str:
        group = self._scanner.group(self._position)
        if group is None:
            return ""
        self._position = group[1] + 1
        return self._source[slice(*group)].strip()

    def _skip_definition(self) -> None:
        """`\\def\\nombre#1{…}`: se salta el nombre, sus parámetros y el cuerpo."""
        body = re.compile(r"[^{}\n]*").match(self._source, self._position)
        self._position = body.end() if body else self._position
        self._skip_arguments(1)

    def _skip_arguments(self, count: int) -> None:
        self._skip_optional()
        for _ in range(count):
            # Admite `\newcommand\nombre` y el canal de `\write18`.
            bare = re.compile(r"\s*(?:\\[A-Za-z@]+|\d+)(?=\s*[\[{])").match(
                self._source, self._position
            )
            if bare:
                self._position = bare.end()
                if bare[0].strip().startswith("\\"):
                    self._skip_optional()
                    continue
            group = self._scanner.group(self._position)
            if group is None:
                return
            self._position = group[1] + 1
            self._skip_optional()

    def _skip_optional(self) -> None:
        while group := self._scanner.optional(self._position):
            self._position = group[1] + 1

    def _append(self, text: str) -> None:
        self._open.buffer.append(text)

    def _append_literal(self, text: str) -> None:
        """Una orden con letras absorbe el espacio que la sigue; `{}` lo conserva."""
        self._append(text)
        if self._source.startswith("{}", self._position):
            self._position += 2
        else:
            self._position = self._scanner.skip_space(self._position)

    def _break_cell(self) -> None:
        if self._open.kind is ParagraphKind.TABLE:
            self._flush()
        else:
            self._append(" ")

    def _flush(self) -> None:
        opened = self._open
        text = opened.buffer.text
        if opened.anchor and not text.strip():
            return
        self._open = _Open(opened.kind, opened.anchor)
        if not text:
            return
        cited = {key for hint in opened.hints for key in hint.keys}
        authors = [hint for hint in opened.author_only if not cited.issuperset(hint.keys)]
        paragraph = RawParagraph(
            text=text,
            kind=opened.kind,
            hints=tuple(sorted([*opened.hints, *authors], key=lambda hint: hint.span.start)),
            anchor=opened.anchor,
        )
        (self._notes if opened.anchor else self._paragraphs).append(paragraph)


def to_plain_text(source: str) -> str:
    return " ".join(paragraph.text for paragraph in LatexReader(source).read())


def custom_commands(source: str) -> set[str]:
    return {first or second for first, second in CUSTOM_DEFINITION.findall(source)}


def _read_page(note: str) -> str | None:
    note = note.replace("~", " ").replace("--", "-").strip()
    return find_cited_page(note) or (note if PAGE_ONLY.fullmatch(note) else None)
