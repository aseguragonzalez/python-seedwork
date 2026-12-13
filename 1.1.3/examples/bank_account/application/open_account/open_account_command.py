from __future__ import annotations

from dataclasses import dataclass

from seedwork.application.commands import Command
from seedwork.application.validation_errors import ValidationErrorDetail, ValidationErrors


@dataclass(frozen=True, kw_only=True)
class OpenAccountCommand(Command):
    account_id: str
    owner_id: str
    initial_balance: float
    currency: str

    def __post_init__(self) -> None:
        # Input shape only; domain rules (e.g. a non-negative balance) stay in Money.
        errors: list[ValidationErrorDetail] = []
        if not self.account_id:
            errors.append(
                ValidationErrorDetail(code="ACCOUNT_ID_REQUIRED", message="account_id is required")
            )
        if not self.owner_id:
            errors.append(
                ValidationErrorDetail(code="OWNER_ID_REQUIRED", message="owner_id is required")
            )
        if errors:
            raise ValidationErrors(errors)
