import unicodedata
from importlib.resources import files
from threading import BoundedSemaphore

from argon2 import PasswordHasher as Argon2
from argon2.exceptions import InvalidHashError, VerificationError

# Segundo perfil recomendado por el RFC 9106: 64 MiB, 3 pasadas y 4 hilos.
MEMORY_KIB = 64 * 1024
PASSES = 3
THREADS = 4
# Limita la memoria que puede ocupar una ráfaga de inicios de sesión.
MAX_CONCURRENT_HASHES = 4


class Argon2PasswordHasher:
    def __init__(
        self, *, memory_kib: int = MEMORY_KIB, passes: int = PASSES, threads: int = THREADS
    ) -> None:
        self._argon2 = Argon2(time_cost=passes, memory_cost=memory_kib, parallelism=threads)
        self._slots = BoundedSemaphore(MAX_CONCURRENT_HASHES)
        self._unknown_account_hash = self.hash("cuenta inexistente")

    def hash(self, password: str) -> str:
        with self._slots:
            return self._argon2.hash(_normalize(password))

    def verify(self, password: str, password_hash: str | None) -> bool:
        with self._slots:
            try:
                self._argon2.verify(
                    password_hash or self._unknown_account_hash, _normalize(password)
                )
            except (VerificationError, InvalidHashError):
                return False
        return password_hash is not None

    def needs_rehash(self, password_hash: str) -> bool:
        return self._argon2.check_needs_rehash(password_hash)


def _normalize(password: str) -> str:
    # Una misma letra acentuada puede llegar con códigos distintos según el teclado.
    return unicodedata.normalize("NFKC", password)


def load_common_passwords() -> frozenset[str]:
    text = files(__package__).joinpath("common_passwords.txt").read_text(encoding="utf-8")
    return frozenset(text.splitlines())
