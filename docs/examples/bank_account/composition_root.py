from __future__ import annotations

from bank_account.application.account_opened_domain_event_handler import (
    AccountOpenedDomainEventHandler,
)
from bank_account.application.deposit_money.deposit_money_command import DepositMoneyCommand
from bank_account.application.deposit_money.deposit_money_handler import DepositMoneyHandler
from bank_account.application.get_balance.bank_account_read_repository import (
    BankAccountReadRepository,
)
from bank_account.application.get_balance.get_balance_handler import GetBalanceHandler
from bank_account.application.get_balance.get_balance_query import GetBalanceQuery
from bank_account.application.open_account.open_account_command import OpenAccountCommand
from bank_account.application.open_account.open_account_handler import OpenAccountHandler
from bank_account.application.send_welcome_email.send_welcome_email_task import SendWelcomeEmailTask
from bank_account.application.send_welcome_email.send_welcome_email_task_handler import (
    SendWelcomeEmailTaskHandler,
)
from bank_account.application.withdraw_money.withdraw_money_command import WithdrawMoneyCommand
from bank_account.application.withdraw_money.withdraw_money_handler import WithdrawMoneyHandler
from bank_account.domain.bank_account_repository import BankAccountRepository
from bank_account.domain.events.account_opened import AccountOpened
from bank_account.infrastructure.in_memory_bank_account_repository import (
    InMemoryBankAccountRepository,
)
from bank_account.infrastructure.in_memory_unit_of_work import InMemoryUnitOfWork

from seedwork.application.commands import CommandBus
from seedwork.application.integration_events import IntegrationEventPublisher
from seedwork.application.queries import QueryBus
from seedwork.domain.unit_of_work import UnitOfWork
from seedwork.infrastructure import (
    CommandBusBuilder,
    DeferredDomainEventBus,
    DomainEventPublishingRepository,
    QueryBusBuilder,
    RegistryCommandBus,
    RegistryQueryBus,
)
from seedwork.testing import InMemoryIntegrationEventPublisher, InMemoryTaskScheduler

# The composition root is the one module that imports every layer, so it lives outside them.


def build_command_bus(
    event_bus: DeferredDomainEventBus,
    repository: BankAccountRepository,
    unit_of_work: UnitOfWork,
) -> CommandBus:
    registry = RegistryCommandBus()
    return (
        CommandBusBuilder(registry)
        .register(OpenAccountCommand, OpenAccountHandler(repository))
        .register(DepositMoneyCommand, DepositMoneyHandler(repository))
        .register(WithdrawMoneyCommand, WithdrawMoneyHandler(repository))
        # First declared is outermost: domain event handlers (and the outbox writes they
        # make) run inside the transaction, before the commit.
        .with_transaction(unit_of_work)
        .with_domain_event_coordination(event_bus)
        .build()
    )


def build_query_bus(repository: BankAccountReadRepository) -> QueryBus:
    registry = RegistryQueryBus()
    return (
        QueryBusBuilder(registry).register(GetBalanceQuery, GetBalanceHandler(repository)).build()
    )


def compose(
    integration_publisher: IntegrationEventPublisher | None = None,
    task_scheduler: InMemoryTaskScheduler | None = None,
) -> tuple[CommandBus, QueryBus]:
    # The domain event buffer and the unit of work's session both live in ContextVars, so one
    # instance of each serves concurrent dispatches.
    unit_of_work = InMemoryUnitOfWork()
    inner_repo = InMemoryBankAccountRepository(unit_of_work)
    event_bus = DeferredDomainEventBus()
    publisher: IntegrationEventPublisher = (
        integration_publisher or InMemoryIntegrationEventPublisher()
    )
    scheduler = task_scheduler or InMemoryTaskScheduler()
    scheduler.register(SendWelcomeEmailTask.TYPE, SendWelcomeEmailTaskHandler())
    event_bus.subscribe(AccountOpened, AccountOpenedDomainEventHandler(publisher, scheduler))
    repository: BankAccountRepository = DomainEventPublishingRepository(inner_repo, event_bus)
    command_bus = build_command_bus(event_bus, repository, unit_of_work)
    query_bus = build_query_bus(inner_repo)
    return command_bus, query_bus
