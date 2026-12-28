"""Reúne el texto de un proyecto LaTeX sin compilarlo ni tocar el disco."""

import posixpath
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from rigor.domain.projects import ExtractionWarning
from rigor.ports.extractor import ExtractionError, ExtractionFailure

MAX_DEPTH = 10
MAX_INCLUDES = 1_000
MAX_SOURCE_LENGTH = 20 * 1024 * 1024
VERBATIM = r"verbatim|Verbatim|lstlisting|minted|comment|filecontents"
IGNORED = re.compile(
    r"(?P<escaped>\\[\\%])"
    r"|(?P<comment>%[^\n]*(?:\n[ \t]*(?P<blank>\n)?)?)"
    rf"|\\begin\{{(?P<name>(?:{VERBATIM})\*?)\}}.*?(?:\\end\{{(?P=name)\}}|\Z)"
    r"|\\(?:verb|lstinline)\*?(?P<mark>[^A-Za-z\s*\\{]).*?(?:(?P=mark)|\n)",
    re.DOTALL,
)
INCLUDE = re.compile(
    r"\\(?:input|include)(?:\s*\{(?P<braced>[^{}\n]*)\}|(?:[ \t]+|(?=[|\"]))(?P<plain>[^\s{}\\]+))"
)
ARGUMENT_SPACE = re.compile(r"[ \t]*(?:\n[ \t]*(?!\n))?")
END_OF_INPUT = re.compile(r"\\endinput\b.*", re.DOTALL)


@dataclass(slots=True)
class SourceTree:
    """`files` son los archivos del proyecto: lo que no está ahí no existe para el lector."""

    files: Mapping[str, str]
    root: str = ""
    warnings: set[ExtractionWarning] = field(default_factory=set)
    _includes: int = 0
    _length: int = 0

    def expand(self, main: str) -> str:
        return self._expand(self.files[main], (main,))

    def find(self, name: str, extension: str) -> str | None:
        """La ruta dentro del proyecto. Si no hay un archivo que se pueda leer, lo anota."""
        name = name.strip().strip('"')
        path = posixpath.normpath(posixpath.join(self.root, name))
        # Una barra vertical pide a TeX que ejecute un comando.
        if name.startswith(("/", "~", "|")) or re.search(r"[\\:|]", name) or path.startswith(".."):
            self.warnings.add(ExtractionWarning.INCLUDE_OUTSIDE_PROJECT)
            return None
        for candidate in (path, f"{path}{extension}"):
            if candidate in self.files:
                return candidate
        self.warnings.add(ExtractionWarning.INCLUDE_NOT_FOUND)
        return None

    def _expand(self, source: str, stack: tuple[str, ...]) -> str:
        source = END_OF_INPUT.sub("", strip_ignored(source))
        self._length += len(source)
        if self._length > MAX_SOURCE_LENGTH:
            raise ExtractionError(ExtractionFailure.TOO_COMPLEX)

        def replace_include(match: re.Match[str]) -> str:
            self._includes += 1
            if self._includes > MAX_INCLUDES:
                raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
            path = self.find(match["braced"] or match["plain"] or "", ".tex")
            if path is None:
                return "\n\n"
            if path in stack or len(stack) >= MAX_DEPTH:
                self.warnings.add(ExtractionWarning.INCLUDE_LOOP)
                return "\n\n"
            return f"\n{self._expand(self.files[path], (*stack, path))}\n"

        return INCLUDE.sub(replace_include, source)


def strip_ignored(source: str) -> str:
    """Quita comentarios y texto literal, donde un `\\cite` no cita nada."""

    def replace_ignored(match: re.Match[str]) -> str:
        if match["escaped"]:
            return match[0]
        if match["comment"]:
            return "\n\n" if match["blank"] else ""
        return " "

    return IGNORED.sub(replace_ignored, source)


class Scanner:
    """Empareja las llaves en una sola pasada, para leer argumentos sin recorrerlos de nuevo."""

    MAX_OPTIONAL_LENGTH = 2_000

    def __init__(self, source: str) -> None:
        self.source = source
        self._closing: dict[int, int] = {}
        opened: list[int] = []
        for match in re.finditer(r"\\.|[{}]", source, re.DOTALL):
            if match[0] == "{":
                opened.append(match.start())
            elif match[0] == "}" and opened:
                self._closing[opened.pop()] = match.start()

    def skip_space(self, position: int) -> int:
        """Salta espacios y un salto de línea; dos separan párrafos."""
        blank = ARGUMENT_SPACE.match(self.source, position)
        return blank.end() if blank else position

    def group(self, position: int) -> tuple[int, int] | None:
        """Inicio y fin del contenido de `{…}`, si empieza ahí."""
        start = self.skip_space(position)
        end = self._closing.get(start)
        return None if end is None else (start + 1, end)

    def optional(self, position: int) -> tuple[int, int] | None:
        """Inicio y fin del contenido de `[…]`, si empieza ahí."""
        start = self.skip_space(position)
        if self.source[start : start + 1] != "[":
            return None
        depth = 0
        current = start
        limit = min(len(self.source), start + self.MAX_OPTIONAL_LENGTH)
        while current < limit:
            character = self.source[current]
            if character == "{":
                current = self._closing.get(current, current)
            elif character in "[]":
                depth += 1 if character == "[" else -1
                if depth == 0:
                    return start + 1, current
            current += 1
        return None
