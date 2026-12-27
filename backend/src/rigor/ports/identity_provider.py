from dataclasses import dataclass, field
from typing import Protocol

from rigor.domain.accounts import ExternalProvider


class IdentityProviderError(Exception):
    """El proveedor no respondió, o su respuesta no sirve para identificar a la persona."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthorizationRequest:
    url: str
    state: str = field(repr=False)
    code_verifier: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ProviderIdentity:
    provider: ExternalProvider
    provider_user_id: str
    email: str
    email_verified: bool
    name: str | None


class IdentityProvider(Protocol):
    def start(self) -> AuthorizationRequest: ...

    def identify(self, code: str, code_verifier: str) -> ProviderIdentity: ...
