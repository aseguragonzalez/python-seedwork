from __future__ import annotations

from collections.abc import Callable
from contextvars import ContextVar
from types import TracebackType
from typing import Self


class InMemoryUnitOfWork:
    """Stand-in for a database transaction, so the example runs the full command bus stack.

    A real unit of work wraps the driver's transaction, and its repositories and outbox
    writers write through the session it opens; that part depends on each project's database
    and driver.

    Like a real one, it keeps its session in a `ContextVar`: one instance serves every
    dispatch, and concurrent dispatches (each in its own asyncio task) never share staged
    writes. Writes enlisted while a session is open are applied on commit and dropped on
    rollback. Outside a session (e.g. a handler test without the bus) they apply immediately.
    """

    def __init__(self) -> None:
        self._staged: ContextVar[list[Callable[[], None]] | None] = ContextVar(
            "in_memory_unit_of_work_staged", default=None
        )

    async def __aenter__(self) -> Self:
        self._staged.set([])
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        writes = self._staged.get() or []
        self._staged.set(None)
        if exc_type is None:
            for write in writes:
                write()
        # Returns None: suppressing the exception would make TransactionalCommandBus
        # return None instead of the failed Result.

    def enlist(self, write: Callable[[], None]) -> None:
        staged = self._staged.get()
        if staged is None:
            write()
        else:
            staged.append(write)
