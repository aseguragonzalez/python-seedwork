from __future__ import annotations

from dataclasses import dataclass

from bank_account.domain.errors.empty_currency_error import EmptyCurrencyError
from bank_account.domain.errors.negative_amount_error import NegativeAmountError

from seedwork.domain.value_object import ValueObject


@dataclass(frozen=True, kw_only=True)
class Money(ValueObject):
    amount: float
    currency: str

    def validate(self) -> None:
        if self.amount < 0:
            raise NegativeAmountError()
        if not self.currency:
            raise EmptyCurrencyError()
