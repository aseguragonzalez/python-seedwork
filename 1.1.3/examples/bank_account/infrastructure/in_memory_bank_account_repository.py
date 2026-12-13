from __future__ import annotations

from bank_account.application.get_balance.balance_response import BalanceResponse
from bank_account.application.get_balance.bank_account_read_repository import (
    BankAccountReadRepository,
)
from bank_account.domain.bank_account import BankAccount
from bank_account.domain.bank_account_id import BankAccountId
from bank_account.domain.bank_account_repository import BankAccountRepository
from bank_account.infrastructure.in_memory_unit_of_work import InMemoryUnitOfWork


class InMemoryBankAccountRepository(BankAccountRepository, BankAccountReadRepository):
    def __init__(self, unit_of_work: InMemoryUnitOfWork) -> None:
        self._unit_of_work = unit_of_work
        self._accounts: dict[BankAccountId, BankAccount] = {}

    async def find_by_id(self, entity_id: BankAccountId) -> BankAccount | None:
        return self._accounts.get(entity_id)

    async def save(self, aggregate: BankAccount) -> None:
        # Stored without its domain events, as a database row would be: otherwise the next
        # command loads them and DomainEventPublishingRepository publishes them again.
        stored = BankAccount.reconstitute(
            id=aggregate.id, owner_id=aggregate.owner_id, balance=aggregate.balance
        )
        self._unit_of_work.enlist(lambda: self._accounts.__setitem__(stored.id, stored))

    async def delete_by_id(self, entity_id: BankAccountId) -> None:
        def delete() -> None:
            self._accounts.pop(entity_id, None)

        self._unit_of_work.enlist(delete)

    async def find_balance(self, account_id: str) -> BalanceResponse | None:
        account = self._accounts.get(BankAccountId(account_id))
        if account is None:
            return None
        return BalanceResponse(
            account_id=account_id,
            balance=account.balance.amount,
            currency=account.balance.currency,
        )
