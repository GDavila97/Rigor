from typing import Protocol


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str: ...

    def verify(self, password: str, password_hash: str | None) -> bool:
        """Sin hash devuelve `False`, pero tarda lo mismo que con uno real."""
        ...

    def needs_rehash(self, password_hash: str) -> bool: ...


class CommonPasswords(Protocol):
    def __contains__(self, password: str) -> bool: ...
