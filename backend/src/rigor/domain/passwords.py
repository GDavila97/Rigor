import re
from collections.abc import Callable

from rigor.domain.validation import require
from rigor.domain.values import EmailAddress

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128
MIN_DISTINCT_CHARACTERS = 5
MAX_DECORATION_LENGTH = 6
DECORATION = re.compile(r"^[\W\d_]+|[\W\d_]+$")
REPETITION = re.compile(r"(.+?)\1+")
# Términos que las listas en inglés no recogen.
LOCAL_COMMON_WORDS = frozenset(
    {"contraseña", "contrasena", "administrador", "bienvenido", "bienvenida", "secreto", "rigor"}
)

type CommonPasswordCheck = Callable[[str], bool]


def require_strong_password(
    password: str, email: EmailAddress, is_common: CommonPasswordCheck
) -> None:
    require(
        len(password) >= MIN_PASSWORD_LENGTH,
        "password",
        f"debe tener al menos {MIN_PASSWORD_LENGTH} caracteres",
    )
    require(
        len(password) <= MAX_PASSWORD_LENGTH,
        "password",
        f"admite hasta {MAX_PASSWORD_LENGTH} caracteres",
    )
    require(
        len(set(password.casefold())) >= MIN_DISTINCT_CHARACTERS,
        "password",
        "es demasiado repetitiva",
    )
    personal = {email.value, email.value.split("@")[0]}
    guessable = any(
        is_common(candidate) or candidate in LOCAL_COMMON_WORDS or candidate in personal
        for candidate in _candidates(password.casefold())
    )
    require(not guessable, "password", "es demasiado común o fácil de adivinar")


def _candidates(password: str) -> set[str]:
    """La contraseña y la palabra de la que parte: `Password2026!` se reduce a `password`."""
    word = DECORATION.sub("", password)
    candidates = {password}
    if len(password) - len(word) <= MAX_DECORATION_LENGTH:
        candidates.add(word)
    for candidate in tuple(candidates):
        if repetition := REPETITION.fullmatch(candidate):
            candidates.add(repetition[1])
    return candidates
