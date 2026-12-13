from __future__ import annotations

from seedwork.domain.domain_error import DomainError


class CurrencyMismatchError(DomainError):
    def __init__(self, expected: str, received: str) -> None:
        super().__init__(
            f"Currency mismatch: expected {expected}, got {received}",
            "CURRENCY_MISMATCH",
        )
