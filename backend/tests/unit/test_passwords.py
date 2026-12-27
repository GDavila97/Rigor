import unicodedata

import pytest

from rigor.adapters.security.passwords import Argon2PasswordHasher, load_common_passwords
from rigor.application.access.credentials import PasswordPolicy
from rigor.domain.errors import InvalidValueError
from rigor.domain.values import EmailAddress

EMAIL = EmailAddress("persona.prueba@example.org")


@pytest.fixture(scope="module")
def hasher() -> Argon2PasswordHasher:
    return Argon2PasswordHasher()


@pytest.fixture(scope="module")
def policy(hasher: Argon2PasswordHasher) -> PasswordPolicy:
    return PasswordPolicy(hasher, load_common_passwords())


@pytest.mark.parametrize(
    "password", ["caballo correcto grapa", "Xk7#mQ2$vL9p", "ñandú volador 8", "dragon8391726405"]
)
def test_accepts_strong_passwords(policy: PasswordPolicy, password: str) -> None:
    policy.require_strong(password, EMAIL)


@pytest.mark.parametrize(
    ("password", "reason"),
    [
        ("corta-11-ca", "al menos 12 caracteres"),
        ("ab cd ef " * 20, "admite hasta 128"),
        ("aaaaaaabbbbbbb", "demasiado repetitiva"),
        ("qwerty123456", "demasiado común"),
        ("QWERTY123456", "demasiado común"),
        ("Password2026!", "demasiado común"),
        ("contraseña123", "demasiado común"),
        ("qwertyqwerty", "demasiado común"),
        ("dragondragondragon", "demasiado común"),
        ("persona.prueba@example.org", "demasiado común"),
        ("persona.prueba99", "demasiado común"),
    ],
)
def test_rejects_weak_passwords(policy: PasswordPolicy, password: str, reason: str) -> None:
    with pytest.raises(InvalidValueError, match=reason) as error:
        policy.hash(password, EMAIL)

    assert error.value.field == "password"
    assert password not in str(error.value)


def test_uses_argon2id_with_the_documented_parameters(hasher: Argon2PasswordHasher) -> None:
    password_hash = hasher.hash("caballo correcto grapa")

    assert password_hash.startswith("$argon2id$v=19$m=65536,t=3,p=4$")
    assert hasher.verify("caballo correcto grapa", password_hash)
    assert not hasher.verify("caballo correcto grapas", password_hash)
    assert not hasher.needs_rehash(password_hash)


def test_the_same_password_has_a_different_hash_each_time(hasher: Argon2PasswordHasher) -> None:
    assert hasher.hash("caballo correcto grapa") != hasher.hash("caballo correcto grapa")


def test_accents_match_however_they_are_typed(hasher: Argon2PasswordHasher) -> None:
    composed = unicodedata.normalize("NFC", "ñandú volador 8")
    decomposed = unicodedata.normalize("NFD", composed)

    assert composed != decomposed
    assert hasher.verify(decomposed, hasher.hash(composed))


def test_without_an_account_the_password_is_checked_anyway(
    hasher: Argon2PasswordHasher, monkeypatch: pytest.MonkeyPatch
) -> None:
    verified = []
    monkeypatch.setattr(
        "argon2.PasswordHasher.verify", lambda _self, value, _password: verified.append(value)
    )

    # Aunque coincidiera con el hash de relleno, sin cuenta nunca es correcta.
    assert not hasher.verify("cuenta inexistente", None)
    assert len(verified) == 1


def test_an_unreadable_hash_never_matches(hasher: Argon2PasswordHasher) -> None:
    assert not hasher.verify("caballo correcto grapa", "hash-de-prueba")


def test_detects_hashes_with_older_parameters(hasher: Argon2PasswordHasher) -> None:
    older = Argon2PasswordHasher(memory_kib=8 * 1024, passes=1, threads=1)

    assert hasher.needs_rehash(older.hash("caballo correcto grapa"))
