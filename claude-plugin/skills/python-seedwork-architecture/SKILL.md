---
name: python-seedwork-architecture
description: Use when writing or changing code in a Python project that depends on python-seedwork (imports `seedwork`), or when starting a new product on that stack (DDD, CQRS, hexagonal) - adding a command, query, domain event, integration event, background task, outbox, repository or unit of work, wiring the composition root, or writing their tests. Tells you which of the package's shipped guides and example files to read for the task.
---

# python-seedwork architecture

The package ships its guides and a complete, tested example inside the installed package. Read them from there rather
than from memory: they match the installed version.

```text
<site-packages>/seedwork/docs/
  best-practices.md        design rules: layers, aggregates, CQRS, domain vs integration events vs tasks
  coding-standards.md      how each building block is written, naming, one module per error
  component-reference.md   every export with its signature, plus the seedwork.testing doubles
  architecture.md          service anatomy: API, subscriber, publisher, worker, outbox, idempotency, tracing
  getting-started.md       the smallest end-to-end walkthrough
  examples/bank_account/   domain/, application/, infrastructure/, composition_root.py, tests/
```

Find it with Glob (`**/site-packages/seedwork/docs/README.md`, usually under `.venv/`) or by running
`python -c "import seedwork, pathlib; print(pathlib.Path(seedwork.__file__).parent / 'docs')"` with the project's
interpreter (`uv run python ...` in a uv project). If `seedwork/docs/` is missing, the installed version predates
shipped docs: read them at <https://github.com/aseguragonzalez/python-seedwork/tree/main/docs>, or suggest upgrading the
package.

When the repository has no code of its own yet, take `examples/bank_account/` as the structural reference: its package
layout, one module per class, one package per use case under `application/`, empty `__init__.py` files (no
re-exports), and a composition root outside the layers. When the repository already has code, follow its existing
conventions first and use the docs for what it doesn't show.

## What to read for each task

Paths below are relative to `docs/`; `example/` means `examples/bank_account/`.

| Task | Example files | Guide sections |
|---|---|---|
| New command | `example/application/open_account/`, `example/tests/test_open_account_handler.py` | coding-standards "Command and handler"; best-practices 3.1, 3.5, 3.6 |
| New query | `example/application/get_balance/`, `example/tests/test_get_balance_handler.py` | coding-standards "Query and handler"; best-practices 3.2 |
| New aggregate, entity or value object | `example/domain/bank_account.py`, `money.py`, `bank_account_id.py`, `errors/` | best-practices 2.1-2.3; coding-standards "Domain layer" |
| New domain event and its handler | `example/domain/events/`, `example/application/account_opened_domain_event_handler.py` | best-practices 2.4, 4.1, 4.4; coding-standards "Domain Events", "DomainEventHandler" |
| Integration event | `example/application/account_opened_integration_event.py`, `example/application/request_context.py` | best-practices 4.2; coding-standards "Integration Events"; architecture 4 |
| Background task | `example/application/send_welcome_email/`, `example/tests/test_send_welcome_email_task_handler.py` | best-practices 4.3; coding-standards "Background Tasks"; architecture 2.7 |
| Outbox (publisher, worker) | none; the example uses in-memory doubles | component-reference "Outbox family"; architecture 2.5, 2.7, 3.1, 3.3 |
| Repository or unit of work | `example/domain/bank_account_repository.py`, `example/infrastructure/` | component-reference "UnitOfWork", "TransactionalCommandBus", "DomainEventPublishingRepository"; coding-standards "Full wiring example" |
| Composition root, bus wiring | `example/composition_root.py` | coding-standards "CommandBus wiring"; component-reference "CommandBusBuilder", "DeferredDomainEventBus" |
| Tests | `example/tests/` | component-reference "Testing layer" |
| Choosing event, integration event or task | - | best-practices 4.4 (decision guide) |

## Where order matters

Wiring a command bus with `CommandBusBuilder`: the first declared step is the outermost. Declare
`.with_transaction(unit_of_work)` before `.with_domain_event_coordination(event_bus)`, so domain event handlers, and
the outbox writes they make, run inside the transaction, before the commit.

Adding a domain event handler: subscribe it on the `DeferredDomainEventBus` in the composition root, the same instance
the `DomainEventPublishingRepository` publishes into and the coordination step dispatches.

What leaves the module: integration events and tasks are written to the outbox inside the command's transaction. An
integration event translates a real domain event and only a domain event handler publishes it; a command handler
never does. A task is scheduled by whoever needs it: the command handler when it is part of the use case, a domain
event handler when it reacts to a domain fact. Never invent a domain event to trigger either. Side effects outside the
database always go through a task.
A domain event handler may change another aggregate of the same module in the same transaction; another module is
reached only through an integration event (coding-standards "DomainEventHandler").

Correlation ID: the entry point (HTTP handler, subscriber, worker, cron) sets the `correlation_id` `ContextVar` once
per operation, from the incoming ID or a new one; integration events and tasks read it with `get()` and no fallback.

## Gotchas

- Without `.with_domain_event_coordination()` nothing dispatches the buffer: handlers never run, and the events stay
  buffered in that context until a later dispatch in the same task.
- A repository's `save` has to store the aggregate without its events (`reconstitute`), or the next command loads the
  old events and publishes them again. `seedwork.testing.InMemoryRepository` stores them as saved, so it suits handler
  unit tests, not a composition root; the example writes its own in-memory repository.
- `TransactionalCommandBus` enters the same unit of work instance on every dispatch: keep the session in a
  `ContextVar`, not an attribute, or concurrent commands share it. `__aexit__` must not suppress the exception, or
  `dispatch()` returns `None` instead of the failed `Result`.
- The event buffer is per `contextvars` context: events published from a child task (`asyncio.gather`,
  `create_task`) never reach the parent's buffer. Events raised while handlers run (a domain event handler that saves
  an aggregate) are not dispatched in the same command: they stay buffered, and the next command in that task delivers
  them inside its own transaction, or discards them if it fails. Dispatching them in further rounds within the same
  command is tracked in <https://github.com/aseguragonzalez/python-seedwork/issues/139>.
- Entities, aggregates and value objects validate in `validate()`, which the base `__post_init__` calls; an override
  of `__post_init__` that doesn't call `super().__post_init__()` skips it and the null-`id` guard. `Command` and `Query` have no hook: they check input in
  `__post_init__` and raise `ValidationErrors`.
- Only a `DomainError` raised inside the command handler becomes `Result.failed`. One raised by a domain event handler
  during coordination propagates as an exception after the rollback. Anything raised while building the command or
  query happens before the bus and reaches the entry point. The query bus maps nothing. An unregistered command or
  query raises `KeyError`.
- The domain event bus routes by the event's exact class: a handler subscribed to a base class doesn't receive
  subclasses.
- A repository port needs `Protocol` among its bases (`class XRepository(Repository[XId, X], Protocol)`); without it,
  an adapter that doesn't inherit from it fails the type check.
- The outbox repositories have to write through the unit of work's session; `OutboxIntegrationEventPublisher` and
  `OutboxTaskScheduler` only call `save`, so atomicity with the aggregate is the repository's.
