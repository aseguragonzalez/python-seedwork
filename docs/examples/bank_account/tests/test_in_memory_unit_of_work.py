from __future__ import annotations

import asyncio

import pytest
from bank_account.infrastructure.in_memory_unit_of_work import InMemoryUnitOfWork


class Rejected(Exception):
    pass


async def test_commit_applies_enlisted_writes() -> None:
    unit_of_work = InMemoryUnitOfWork()
    applied: list[str] = []

    async with unit_of_work:
        unit_of_work.enlist(lambda: applied.append("a"))
        assert applied == []

    assert applied == ["a"]


async def test_exception_drops_enlisted_writes_and_propagates() -> None:
    unit_of_work = InMemoryUnitOfWork()
    applied: list[str] = []

    with pytest.raises(Rejected):
        async with unit_of_work:
            unit_of_work.enlist(lambda: applied.append("a"))
            raise Rejected()

    assert applied == []


async def test_write_outside_a_session_applies_immediately() -> None:
    unit_of_work = InMemoryUnitOfWork()
    applied: list[str] = []

    unit_of_work.enlist(lambda: applied.append("a"))

    assert applied == ["a"]


async def test_concurrent_sessions_do_not_share_writes() -> None:
    unit_of_work = InMemoryUnitOfWork()
    applied: list[str] = []

    async def work(name: str, fail: bool) -> None:
        async with unit_of_work:
            unit_of_work.enlist(lambda: applied.append(name))
            await asyncio.sleep(0)  # let the other task enter its own session
            if fail:
                raise Rejected()

    results = await asyncio.gather(
        work("ok", False), work("rejected", True), return_exceptions=True
    )

    assert isinstance(results[1], Rejected)
    assert applied == ["ok"]
