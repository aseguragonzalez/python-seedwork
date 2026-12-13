from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Any

import pytest
from bank_account.application.deposit_money.deposit_money_command import DepositMoneyCommand
from bank_account.application.get_balance.get_balance_query import GetBalanceQuery
from bank_account.application.open_account.open_account_command import OpenAccountCommand
from bank_account.application.request_context import correlation_id
from bank_account.application.withdraw_money.withdraw_money_command import WithdrawMoneyCommand
from bank_account.composition_root import compose

from seedwork.application.integration_events import IntegrationEvent
from seedwork.testing import InMemoryIntegrationEventPublisher, InMemoryTaskScheduler


class BrokerDownError(Exception):
    pass


class FailingPublisher:
    """Fails for one aggregate, after the command has staged its write."""

    def __init__(self, fail_for: str, barrier: asyncio.Barrier | None = None) -> None:
        self._fail_for = fail_for
        self._barrier = barrier
        self.published: list[IntegrationEvent[Any]] = []

    async def publish(self, events: Sequence[IntegrationEvent[Any]]) -> None:
        if self._barrier is not None:
            await self._barrier.wait()
        for event in events:
            if event.aggregate_id == self._fail_for:
                raise BrokerDownError()
        self.published.extend(events)


async def test_compose_open_account_publishes_integration_event() -> None:
    publisher = InMemoryIntegrationEventPublisher()
    command_bus, _ = compose(integration_publisher=publisher)

    await command_bus.dispatch(
        OpenAccountCommand(
            account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR"
        )
    )

    assert len(publisher.published) == 1
    event = publisher.published[0]
    assert event.type == "bank_account.account_opened"
    assert event.aggregate_id == "acc-1"
    assert event.causation_id is not None
    assert event.payload["initial_balance"] == 100.0
    assert event.payload["currency"] == "EUR"


async def test_compose_deposit_money() -> None:
    command_bus, _ = compose()

    await command_bus.dispatch(
        OpenAccountCommand(
            account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR"
        )
    )
    result = await command_bus.dispatch(
        DepositMoneyCommand(account_id="acc-1", amount=50.0, currency="EUR")
    )

    assert result.is_ok


async def test_compose_withdraw_money() -> None:
    command_bus, _ = compose()

    await command_bus.dispatch(
        OpenAccountCommand(
            account_id="acc-1", owner_id="user-1", initial_balance=200.0, currency="EUR"
        )
    )
    result = await command_bus.dispatch(
        WithdrawMoneyCommand(account_id="acc-1", amount=80.0, currency="EUR")
    )

    assert result.is_ok


async def test_compose_publishes_each_domain_event_once() -> None:
    publisher = InMemoryIntegrationEventPublisher()
    command_bus, _ = compose(integration_publisher=publisher)

    await command_bus.dispatch(
        OpenAccountCommand(
            account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR"
        )
    )
    await command_bus.dispatch(DepositMoneyCommand(account_id="acc-1", amount=50.0, currency="EUR"))

    assert len(publisher.published) == 1


async def test_compose_exception_after_save_rolls_the_account_back() -> None:
    command_bus, query_bus = compose(integration_publisher=FailingPublisher(fail_for="acc-1"))

    with pytest.raises(BrokerDownError):
        await command_bus.dispatch(
            OpenAccountCommand(
                account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR"
            )
        )

    assert await query_bus.ask(GetBalanceQuery(account_id="acc-1")) is None


async def test_compose_entry_point_correlation_id_reaches_event_and_task() -> None:
    publisher = InMemoryIntegrationEventPublisher()
    scheduler = InMemoryTaskScheduler()
    command_bus, _ = compose(integration_publisher=publisher, task_scheduler=scheduler)

    correlation_id.set("corr-1")
    await command_bus.dispatch(
        OpenAccountCommand(
            account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR"
        )
    )

    assert publisher.published[0].correlation_id == "corr-1"
    assert scheduler.scheduled[0].correlation_id == "corr-1"


async def test_compose_concurrent_commit_and_rollback_stay_isolated() -> None:
    # Both commands hold a staged write when one commits and the other rolls back, so a unit
    # of work that kept its writes in an attribute instead of a ContextVar would fail here.
    publisher = FailingPublisher(fail_for="acc-2", barrier=asyncio.Barrier(2))
    command_bus, query_bus = compose(integration_publisher=publisher)

    results = await asyncio.gather(
        command_bus.dispatch(
            OpenAccountCommand(
                account_id="acc-1", owner_id="user-1", initial_balance=1.0, currency="EUR"
            )
        ),
        command_bus.dispatch(
            OpenAccountCommand(
                account_id="acc-2", owner_id="user-2", initial_balance=1.0, currency="EUR"
            )
        ),
        return_exceptions=True,
    )

    assert isinstance(results[1], BrokerDownError)
    assert await query_bus.ask(GetBalanceQuery(account_id="acc-1")) is not None
    assert await query_bus.ask(GetBalanceQuery(account_id="acc-2")) is None
    assert [event.aggregate_id for event in publisher.published] == ["acc-1"]
