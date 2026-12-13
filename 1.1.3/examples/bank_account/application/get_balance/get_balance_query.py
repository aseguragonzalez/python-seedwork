from __future__ import annotations

from dataclasses import dataclass

from bank_account.application.get_balance.balance_response import BalanceResponse

from seedwork.application.queries import Query
from seedwork.application.validation_errors import ValidationErrorDetail, ValidationErrors


@dataclass(frozen=True, kw_only=True)
class GetBalanceQuery(Query[BalanceResponse]):
    account_id: str

    def __post_init__(self) -> None:
        # The query bus maps no errors, so input is checked here, before ask().
        if not self.account_id:
            raise ValidationErrors(
                [
                    ValidationErrorDetail(
                        code="ACCOUNT_ID_REQUIRED", message="account_id is required"
                    )
                ]
            )
