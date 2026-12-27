class DomainError(Exception):
    """Regla del dominio incumplida. El mensaje puede mostrarse: nunca incluye el valor recibido."""


class InvalidValueError(DomainError):
    def __init__(self, field: str, reason: str) -> None:
        super().__init__(f"{field}: {reason}")
        self.field = field
        self.reason = reason


class InvalidTransitionError(DomainError):
    pass


class NotFoundError(DomainError):
    pass


class ConflictError(DomainError):
    pass


class ForbiddenError(DomainError):
    pass


class InvalidCredentialsError(DomainError):
    def __init__(self) -> None:
        super().__init__("El correo o la contraseña no son correctos")


class TooManyAttemptsError(DomainError):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("Demasiados intentos. Intenta de nuevo más tarde")
        self.retry_after_seconds = retry_after_seconds


class UnauthenticatedError(DomainError):
    def __init__(self) -> None:
        super().__init__("Hace falta iniciar sesión")
