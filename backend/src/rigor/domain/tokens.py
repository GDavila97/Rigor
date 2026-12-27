"""Secretos aleatorios de un solo dueño. La base solo guarda su hash."""

import hashlib
import secrets

TOKEN_BYTES = 32
# Sin 0, 1, I ni O, que se confunden al copiarlos a mano.
CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
CODE_GROUPS = 5
CODE_GROUP_LENGTH = 4


def new_token() -> str:
    return secrets.token_urlsafe(TOKEN_BYTES)


def hash_token(token: str) -> str:
    # Un hash rápido basta: el token es aleatorio y no se puede adivinar probando.
    return hashlib.sha256(token.encode()).hexdigest()


def new_setup_code() -> str:
    groups = (
        "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_GROUP_LENGTH))
        for _ in range(CODE_GROUPS)
    )
    return "-".join(groups)


def hash_setup_code(code: str) -> str:
    return hash_token("".join(code.split()).replace("-", "").upper())
