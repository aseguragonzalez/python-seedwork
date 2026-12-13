from __future__ import annotations

from seedwork.domain.domain_error import DomainError


class EmptyCurrencyError(DomainError):
    def __init__(self) -> None:
        super().__init__("Currency cannot be empty", "EMPTY_CURRENCY")
