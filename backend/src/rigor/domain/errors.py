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
