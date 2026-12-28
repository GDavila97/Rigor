import re
import unicodedata

from rigor.domain.values import TextSpan

# Invisibles o sin representación en la base: controles, guion opcional y sustitutos sueltos.
UNWANTED = re.compile("[\x00-\x08\x0e-\x1f\x7f\u00ad\u200b\u2060\ufeff\ud800-\udfff]")
NOT_ALPHANUMERIC = re.compile(r"[\W_]+")


def collapse(text: str) -> str:
    return re.sub(r"\s+", " ", UNWANTED.sub("", text))


def clean(text: str) -> str:
    return collapse(text).strip()


def fold(text: str) -> str:
    """Sin acentos, mayúsculas ni signos, para comparar."""
    decomposed = unicodedata.normalize("NFKD", text)
    letters = "".join(char for char in decomposed if not unicodedata.combining(char))
    return NOT_ALPHANUMERIC.sub(" ", letters.casefold()).strip()


def word_set(words: str) -> frozenset[str]:
    return frozenset(fold(word) for word in words.split())


class TextBuffer:
    """Une trozos de texto con los espacios ya normalizados, sin perder las posiciones."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self.position = 0
        self._ends_in_space = True

    def append(self, text: str) -> None:
        chunk = collapse(text)
        if self._ends_in_space:
            chunk = chunk.removeprefix(" ")
        if chunk:
            self._parts.append(chunk)
            self.position += len(chunk)
            self._ends_in_space = chunk.endswith(" ")

    @property
    def text(self) -> str:
        return "".join(self._parts).rstrip()

    def span_from(self, start: int) -> TextSpan | None:
        """Lo añadido desde `start`, sin espacios en los extremos."""
        added = "".join(self._parts)[start:]
        content = added.strip()
        if not content:
            return None
        first = start + len(added) - len(added.lstrip())
        return TextSpan(first, first + len(content))
