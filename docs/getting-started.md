# Getting Started

This guide walks through building a minimal bounded context with python-seedwork. The running example is a bank account domain that can open accounts, deposit money, and read the balance. For a more complete bank account example, see [`examples/bank_account/`](examples/bank_account/).

## 1. Install

```bash
pip install python-seedwork
```

Requires Python 3.12+.

## 2. Define value objects

Value objects are immutable domain concepts identified entirely by their attributes. Subclass `ValueObject` as a frozen dataclass and override `validate()` to enforce invariants — `ValueObject.__post_init__` calls it automatically.

```python
from dataclasses import dataclass
from seedwork.domain import DomainError, ValueObject


class NegativeAmountError(DomainError):
    def __init__(self) -> None:
        super().__init__("Amount cannot be negative", "NEGATIVE_AMOUNT")


class EmptyCurrencyError(DomainError):
    def __init__(self) -> None:
        super().__init__("Currency cannot be empty", "EMPTY_CURRENCY")


@dataclass(frozen=True, kw_only=True)
class Money(ValueObject):
    amount: float
    currency: str

    def validate(self) -> None:
        if self.amount < 0:
            raise NegativeAmountError()
        if not self.currency:
            raise EmptyCurrencyError()


Money(amount=10.0, currency="EUR") == Money(amount=10.0, currency="EUR")  # True
Money(amount=10.0, currency="EUR") == Money(amount=20.0, currency="EUR")  # False
```

## 3. Define domain errors

Always subclass `DomainError` with a named class. The `code` string is used for machine-readable error identification at the API boundary. In a project, each error goes in its own module under `domain/errors/` (as in the example); this guide keeps them inline.

```python
from seedwork.domain import DomainError


class InsufficientFundsError(DomainError):
    def __init__(self) -> None:
        super().__init__("Insufficient funds", "INSUFFICIENT_FUNDS")


class AccountNotFoundError(DomainError):
    def __init__(self, account_id: str) -> None:
        super().__init__(f"Account {account_id} not found", "ACCOUNT_NOT_FOUND")
```

## 4. Define domain events

Domain events record meaningful state changes. Define a typed payload dataclass, then extend `BaseDomainEvent[TPayload]` with a `create()` classmethod that takes plain data and builds the payload internally — the aggregate calls `create()`, never the constructor directly. Name events in past tense.

```python
from dataclasses import dataclass
from typing import Self
from seedwork.domain import BaseDomainEvent


@dataclass(frozen=True, kw_only=True)
class AccountOpenedPayload:
    initial_balance: float
    currency: str


@dataclass(frozen=True)
class AccountOpened(BaseDomainEvent[AccountOpenedPayload]):
    @classmethod
    def create(cls, initial_balance: float, currency: str, aggregate_id: str) -> Self:
        return cls(
            payload=AccountOpenedPayload(initial_balance=initial_balance, currency=currency),
            aggregate_id=aggregate_id,
        )


@dataclass(frozen=True, kw_only=True)
class MoneyDepositedPayload:
    amount: float
    currency: str


@dataclass(frozen=True)
class MoneyDeposited(BaseDomainEvent[MoneyDepositedPayload]):
    @classmethod
    def create(cls, amount: float, currency: str, aggregate_id: str) -> Self:
        return cls(
            payload=MoneyDepositedPayload(amount=amount, currency=currency),
            aggregate_id=aggregate_id,
        )
```

`aggregate_id` is required — every event must be traceable back to the aggregate that raised it. `id` (UUID) and `occurred_at` (UTC timestamp) are generated automatically.

## 5. Build an aggregate root

Aggregate roots are frozen dataclasses. All state-change methods return a new instance — aggregates are fully immutable. Use `_evolve(**changes)._record(*events)` to produce new instances with updated state and appended events. `Entity.validate()` is abstract, so every aggregate must override it — return `None` if there's nothing to check.

Two factory patterns apply: a named constructor (`open`, `create`) for new aggregates, and `reconstitute` for loading from persistence.

```python
from dataclasses import dataclass
from typing import NewType, Self
from seedwork.domain import AggregateRoot


BankAccountId = NewType("BankAccountId", str)


@dataclass(frozen=True, eq=False, kw_only=True)
class BankAccount(AggregateRoot[BankAccountId]):
    balance: Money

    def validate(self) -> None:
        pass

    @classmethod
    def open(cls, id: BankAccountId, initial_balance: Money) -> Self:
        return cls(id=id, balance=initial_balance)._record(
            AccountOpened.create(
                initial_balance=initial_balance.amount,
                currency=initial_balance.currency,
                aggregate_id=str(id),
            )
        )

    @classmethod
    def reconstitute(cls, id: BankAccountId, balance: Money) -> Self:
        return cls(id=id, balance=balance)  # no domain_events — already published

    def deposit(self, amount: Money) -> Self:
        new_balance = Money(
            amount=self.balance.amount + amount.amount,
            currency=self.balance.currency,
        )
        return self._evolve(balance=new_balance)._record(
            MoneyDeposited.create(
                amount=amount.amount,
                currency=amount.currency,
                aggregate_id=str(self.id),
            )
        )

    def withdraw(self, amount: Money) -> Self:
        if amount.amount > self.balance.amount:
            raise InsufficientFundsError()
        return self._evolve(
            balance=Money(
                amount=self.balance.amount - amount.amount,
                currency=self.balance.currency,
            )
        )
```

## 6. Define the repository interface

Repository interfaces live in the domain layer. Implementations live in infrastructure.

```python
from typing import Protocol

from seedwork.domain import Repository


class BankAccountRepository(Repository[BankAccountId, BankAccount], Protocol):
    pass
```

Keep `Protocol` in the bases: without it the port becomes a plain class, and an adapter that doesn't inherit from it no longer satisfies it for the type checker.

## 7. Define commands and handlers

Commands represent write intentions. The handler's job is orchestration only: load the aggregate, call the domain method, save the returned instance. `CommandHandler` is a structural `Protocol` — the method must be named `handle`.

A command can check its input shape in `__post_init__` and raise `ValidationErrors`; that happens when the entry point builds the command, before the bus, so the entry point handles it (see `examples/bank_account/application/open_account/open_account_command.py`).

```python
from dataclasses import dataclass
from seedwork.application import Command, CommandHandler


@dataclass(frozen=True, kw_only=True)
class DepositMoneyCommand(Command):
    account_id: str
    amount: float
    currency: str


class DepositMoneyHandler(CommandHandler[DepositMoneyCommand]):
    def __init__(self, repository: BankAccountRepository) -> None:
        self._repository = repository

    async def handle(self, command: DepositMoneyCommand) -> None:
        account_id = BankAccountId(command.account_id)
        account = await self._repository.find_by_id(account_id)
        if account is None:
            raise AccountNotFoundError(command.account_id)

        updated = account.deposit(Money(amount=command.amount, currency=command.currency))
        await self._repository.save(updated)
        # DomainEventPublishingRepository publishes events after save automatically
```

## 8. Define queries and handlers

Queries are read-only. Each query declares its return type as a type parameter — `QueryBus.ask` is fully typed at the call site with no casts. `QueryHandler` is also a structural `Protocol` — the method must be named `handle`.

Define a dedicated read repository as an ad-hoc `Protocol` in the application layer. Never pass a domain `Repository` to a query handler.

```python
from dataclasses import dataclass
from typing import Protocol
from seedwork.application import Query, QueryHandler


@dataclass(frozen=True)
class BalanceResponse:
    account_id: str
    balance: float
    currency: str


@dataclass(frozen=True, kw_only=True)
class GetBalanceQuery(Query[BalanceResponse]):
    account_id: str


class BankAccountReadRepository(Protocol):
    async def find_balance(self, account_id: str) -> BalanceResponse | None: ...


class GetBalanceHandler(QueryHandler[GetBalanceQuery, BalanceResponse]):
    def __init__(self, repository: BankAccountReadRepository) -> None:
        self._repository = repository

    async def handle(self, query: GetBalanceQuery) -> BalanceResponse | None:
        return await self._repository.find_balance(query.account_id)
```

## 9. Wire the buses

Assemble the bus stack in a composition root, outside the layers. Both builders take the underlying registry — `RegistryCommandBus` / `RegistryQueryBus` — as a constructor argument. Wrap the repository with `DomainEventPublishingRepository` so the aggregate's events go to the `DeferredDomainEventBus` after every `save`, and declare `with_domain_event_coordination` so the bus delivers them to their handlers once the command succeeds — without it, handlers never run.

The repository below is in memory, for the walkthrough. It stores the aggregate without its `domain_events` (through `reconstitute`), as a database row would; an aggregate stored with them would publish them again on the next command.

```python
from seedwork.infrastructure import (
    CommandBusBuilder,
    DeferredDomainEventBus,
    DomainEventPublishingRepository,
    QueryBusBuilder,
    RegistryCommandBus,
    RegistryQueryBus,
)


class InMemoryBankAccountRepository(BankAccountRepository, BankAccountReadRepository):
    def __init__(self) -> None:
        self._accounts: dict[BankAccountId, BankAccount] = {}

    async def find_by_id(self, entity_id: BankAccountId) -> BankAccount | None:
        return self._accounts.get(entity_id)

    async def save(self, aggregate: BankAccount) -> None:
        self._accounts[aggregate.id] = BankAccount.reconstitute(
            id=aggregate.id, balance=aggregate.balance
        )

    async def delete_by_id(self, entity_id: BankAccountId) -> None:
        self._accounts.pop(entity_id, None)

    async def find_balance(self, account_id: str) -> BalanceResponse | None:
        account = self._accounts.get(BankAccountId(account_id))
        if account is None:
            return None
        return BalanceResponse(
            account_id=account_id,
            balance=account.balance.amount,
            currency=account.balance.currency,
        )


event_bus = DeferredDomainEventBus()
repository = InMemoryBankAccountRepository()
publishing_repository = DomainEventPublishingRepository(repository, event_bus)

# Write side
command_bus = (
    CommandBusBuilder(RegistryCommandBus())
    .register(DepositMoneyCommand, DepositMoneyHandler(publishing_repository))
    .with_domain_event_coordination(event_bus)
    .build()
)

# Read side
query_bus = (
    QueryBusBuilder(RegistryQueryBus())
    .register(GetBalanceQuery, GetBalanceHandler(repository))
    .build()
)
```

Subscribe domain event handlers on the same bus: `event_bus.subscribe(MoneyDeposited, handler)`. With a database, add `.with_transaction(unit_of_work)` before `.with_domain_event_coordination(...)` so the handlers run inside the transaction; `examples/bank_account/composition_root.py` and `infrastructure/in_memory_unit_of_work.py` show the full stack.

## 10. Dispatch

```python
# Commands return Result — DomainError is caught and converted to Result.failed
result = await command_bus.dispatch(
    DepositMoneyCommand(account_id="acc-1", amount=50.0, currency="EUR")
)
if result.is_failed:
    for error in result.errors:
        print(error.code, error.description)

# Queries return the declared result type or None
balance = await query_bus.ask(GetBalanceQuery(account_id="acc-1"))
# balance: BalanceResponse | None  ← inferred, no cast needed
if balance is None:
    ...  # account not found
```

## Next steps

- [`docs/examples/bank_account/`](examples/bank_account/) — complete, tested bounded context: domain, application, in-memory infrastructure (repository and unit of work), the composition root and tests.
- [Component Reference](component-reference.md) — detailed documentation on every class and protocol.
- [Coding Standards](coding-standards.md) — conventions aligned with DDD and Clean Architecture.
