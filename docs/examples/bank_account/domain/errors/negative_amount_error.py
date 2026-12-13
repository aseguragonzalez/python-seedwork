from __future__ import annotations

from seedwork.domain.domain_error import DomainError


class NegativeAmountError(DomainError):
    def __init__(self) -> None:
        super().__init__("Amount cannot be negative", "NEGATIVE_AMOUNT")
