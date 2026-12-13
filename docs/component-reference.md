# Component Reference

All components are exported from the package root (`seedwork`) and from their layer package (`seedwork.domain`, `seedwork.application`, `seedwork.infrastructure`), except the testing layer, which is exported from `seedwork.testing` only and is for tests — never import it from production code.

---

## Domain layer

### `Entity[TId]`

- **Role:** Base class for DDD entities. Identity over attributes — two entities are equal when they share the same `id` of the same concrete class, regardless of other fields.
- **Usage:** Subclass as `@dataclass(frozen=True, eq=False, kw_only=True)` and declare `id` via inheritance. `Entity` is an `ABC` with an abstract `validate() -> None` — every subclass must override it (return `None`/`pass` if there are no extra invariants). `Entity.__post_init__` raises `NullEntityIdError` if `id` is `None`, then calls `self.validate()`. **Do not override `__post_init__`** in a subclass — it would shadow the base implementation and silently skip both the null-`id` guard and the `validate()` dispatch unless you remember to call `super().__post_init__()`. Put invariant checks in `validate()` instead.
- **Key methods:** `__eq__` compares by `id` when both objects are the same concrete class. `__hash__` is based on `id`. `_evolve(**changes) -> Self` returns a new instance with the given fields replaced.

### `AggregateRoot[TId]`

- **Role:** Root of an aggregate. Single entry point for state changes. Accumulates domain events without side effects — all behavior methods return new instances.
- **Fields:** `domain_events: tuple[DomainEvent, ...]` — immutable, keyword-only, excluded from `repr`, `hash`, and `eq`. Defaults to `()`.
- **Key methods:** `_evolve(**changes) -> Self` — inherited from `Entity`; produces a new instance with updated fields. `_record(*events) -> Self` — returns a new instance with the given events appended to `domain_events`.
- **Usage pattern:** Use two factory patterns: `open`/`create` for new aggregates — construct the instance, then chain `._record(EventClass.create(...))` to attach the raised event; `reconstitute` for loading from persistence — construct with no `._record(...)` call (those events have already been published). Behavior methods chain `self._evolve(**state_change)._record(EventClass.create(...))` and return the new instance. `DomainEventPublishingRepository` reads `domain_events` and publishes after `save`. Every concrete `AggregateRoot` must still implement `Entity.validate()`.

### `ValueObject`

- **Role:** Immutable domain concept defined entirely by its attributes. Subclass as `@dataclass(frozen=True, kw_only=True)`. Equality and hashing are structural — delegated to the dataclass.
- **Usage:** Declare fields directly on the subclass. Override `validate() -> None` for invariant checks — `ValueObject.__post_init__` calls it automatically, and the default implementation is a no-op, so overriding is optional (unlike `Entity`, which makes it abstract). Raise a `DomainError` subclass on invalid input (one module per error, e.g. `domain/errors/negative_amount_error.py`). All fields are keyword-only.

### `DomainEvent` / `BaseDomainEvent[TPayload]`

- `DomainEvent` — Protocol defining the structural interface for domain events: `id: str`, `occurred_at: datetime` and `aggregate_id: str`.
- `BaseDomainEvent[TPayload]` — frozen, keyword-only dataclass. Declares `payload: TPayload` and `aggregate_id: str` (both **required**, no defaults), then `id: str` (defaults to a UUID) and `occurred_at: datetime` (defaults to UTC now).
- **Pattern:** define a frozen payload dataclass, then a frozen event extending `BaseDomainEvent[Payload]` with a `create()` classmethod that takes plain data and builds the payload internally. Name events in past tense. Keep payload fields primitive (serializable).
- Handlers are looked up by the event's exact class (`type(event)`): a handler subscribed to a base class does not receive its subclasses.

```python
@dataclass(frozen=True, kw_only=True)
class MoneyDepositedPayload:
    amount: float
    currency: str

@dataclass(frozen=True)
class MoneyDeposited(BaseDomainEvent[MoneyDepositedPayload]):
    @classmethod
    def create(cls, amount: float, currency: str, aggregate_id: str) -> "MoneyDeposited":
        return cls(
            payload=MoneyDepositedPayload(amount=amount, currency=currency),
            aggregate_id=aggregate_id,
        )
```

### `Repository[TId, TAggregate]`

- **Methods:** `find_by_id(entity_id: TId) -> TAggregate | None`, `save(aggregate: TAggregate) -> None`, `delete_by_id(entity_id: TId) -> None`. All are `async`.
- Define a typed sub-interface in the domain layer; implement in infrastructure.

### `UnitOfWork`

- **Protocol** (structural — no inheritance required). Implementations must provide `__aenter__(self) -> Self` and `__aexit__(self, exc_type, exc_val, exc_tb) -> None`. `__aexit__` should commit when `exc_type is None` and roll back otherwise — `TransactionalCommandBus` relies on this contract. If the commit itself fails, the exception propagates to the caller.
- `__aexit__` must not suppress the exception (return `None`/`False`): `TransactionalCommandBus` rolls back a failed `Result` by raising inside the block, so a suppressing `__aexit__` makes `dispatch()` return `None`.
- `TransactionalCommandBus` enters the same instance on every dispatch, so it must keep its session (connection, transaction, staged writes) per execution context — e.g. in a `ContextVar` — not in an instance attribute; otherwise concurrent commands share one transaction. See `examples/bank_account/infrastructure/in_memory_unit_of_work.py`.

### `DomainError`

- Base `Exception` subclass. Constructor `(message: str, code: str)`. Exposes `self.code`. Always subclass with a named class — `DomainError` itself is not meant to be raised directly.

---

## Application layer

### `Result` / `ResultError`

- `Result.ok()` / `Result.failed(errors: Sequence[ResultError])` — both class methods. `.errors: tuple[ResultError, ...]` (immutable).
- Check with the `is_ok` and `is_failed` **properties** — no parentheses: `if result.is_failed: ...`
- Do not write `if result.ok:` — `ok` is the class method that *builds* a success, so the expression is always truthy and every failure reads as success. `Result` has no `ok` instance attribute at all; accessing `result.ok` returns the bound classmethod object itself, which is always truthy.
- Use for expected domain failures at the application boundary; let infrastructure exceptions propagate.

### `Command` / `CommandBus` / `CommandHandler[TCommand]`

- `Command` — frozen dataclass base with no fields and no validation hook. Subclass as `@dataclass(frozen=True, kw_only=True)` and declare fields directly; check input shape in `__post_init__` and raise `ValidationErrors`.
- `CommandHandler[TCommand]` — Protocol. `handle(self, command: TCommand) -> None` (async). The method must be named `handle` — buses call it structurally, so a differently named method fails silently at dispatch time rather than at class definition.
- `CommandBus` — Protocol. `dispatch(self, command: Command) -> Result` (async).

### `Query[TResult]` / `QueryBus` / `QueryHandler[TQuery, TResult]`

- `Query[TResult]` — generic frozen dataclass base. Subclass as `@dataclass(frozen=True, kw_only=True)` and declare the result type as a type parameter: `class MyQuery(Query[MyResponse])`. Validate input in `__post_init__`: the query bus converts no exception into a result.
- `QueryHandler[TQuery, TResult]` — Protocol. `handle(self, query: TQuery) -> TResult | None` (async). Return `None` to signal absence.
- `QueryBus` — Protocol. `ask(self, query: Query[TResult]) -> TResult | None` (async). The return type is inferred from the query's type parameter — no `Any`, no cast at the call site.

### `DomainEventBus` family

- `DomainEventBusPublisher` — Protocol. `publish(self, events: Sequence[DomainEvent]) -> None` (async). Accepts any sequence — tuples from `aggregate.domain_events` are passed directly.
- `DomainEventHandler[TEvent]` — Protocol. `handle(self, event: TEvent) -> None` (async).
- `DomainEventBusSubscriber` — Protocol. `subscribe(self, event_type: type[TEvent], handler: DomainEventHandler[TEvent]) -> None`.
- `DomainEventBus` — Protocol combining both, plus `dispatch() -> None` (async) and `discard() -> None`. `DeferredDomainEventBus` (infrastructure layer) is the concrete implementation.
- Do not inject a `DomainEventBusPublisher` into command handlers — wrap the repository with `DomainEventPublishingRepository` instead.

### `IntegrationEvent` family

- `BaseIntegrationEvent[TPayload]` — frozen, keyword-only dataclass. Declares `type: str`, `version: str`, `aggregate_id: str`, `payload: TPayload`, `correlation_id: str` (all required), then `id` (UUID default), `occurred_at` (UTC now default), `causation_id: str | None = None`, `metadata: dict[str, str] | None = None`.
- `IntegrationEvent[TPayload]` — Protocol mirroring the same structural shape, for adapters that don't want to inherit `BaseIntegrationEvent`.
- `IntegrationEventPublisher` — Protocol. `publish(self, events: Sequence[IntegrationEvent[Any]]) -> None` (async).
- `IntegrationEventHandler[TIntegrationEvent]` — Protocol. `handle(self, event: TIntegrationEvent) -> None` (async).
- Published only from a domain event handler, as the translation of a real domain event; a command handler never publishes one.
- Use integration events to notify other bounded contexts; keep them versioned (`version`) and traceable (`correlation_id`/`causation_id`) since, unlike domain events, they cross process/service boundaries.

### `BackgroundTask` family

- `BackgroundTask[TPayload]` — Protocol: `id`, `type`, `payload: TPayload`, `correlation_id`, `causation_id: str | None`, `metadata: dict[str, str] | None`.
- `BaseBackgroundTask[TPayload]` — frozen, keyword-only dataclass implementation of the same shape. `type`, `payload`, `correlation_id` are required; `id` defaults to a UUID; `causation_id`/`metadata` default to `None`.
- `TaskScheduler` — Protocol. `schedule(self, task: BackgroundTask[Any]) -> None` (async).
- `TaskHandler[TTask]` — Protocol. `handle(self, task: TTask) -> None` (async).
- Use for side effects outside the database (e.g. sending an email), scheduled through a `TaskScheduler` inside the command's transaction rather than performed inline, so they happen only after commit. Scheduled by whoever needs it: the command handler when the task is part of the use case, or a domain event handler when it reacts to a domain fact.

### `ValidationErrorDetail` / `ValidationErrors`

- `ValidationErrorDetail` — frozen, keyword-only dataclass: `code: str`, `message: str`.
- `ValidationErrors` — `Exception` subclass. Constructor `(errors: list[ValidationErrorDetail])`. Exposes `self.errors`. Use for input-shape validation at the application boundary (e.g. a command's fields), distinct from `DomainError`, which represents a broken domain invariant. It is raised while the entry point builds the command or query, before the bus, so the entry point handles it; no bus converts it into a `Result`. For the same reason a `DomainError` raised in a command's `__post_init__` reaches the entry point as an exception, not as `Result.failed`.

---

## Infrastructure layer

### `RegistryCommandBus`

- Routes commands to handlers via in-process registry keyed by command class.
- `register(command_type, handler)`, `dispatch(command) -> Result`.
- Catches `DomainError` and converts to `Result.failed`. All other exceptions propagate.
- Raises `KeyError` when no handler is registered for the command type. Routing is by exact class.

```python
bus = RegistryCommandBus()
bus.register(OpenAccountCommand, OpenAccountHandler(repo))

result = await bus.dispatch(
    OpenAccountCommand(account_id="acc-1", owner_id="user-1", initial_balance=100.0, currency="EUR")
)
result.is_ok  # True

# DomainError → Result.failed
result = await bus.dispatch(...)  # handler raises InsufficientFundsError
result.is_failed       # True
result.errors[0].code  # "INSUFFICIENT_FUNDS"
```

### `RegistryQueryBus`

- Same registry pattern for queries. `register(query_type, handler)`, `ask(query) -> TResult | None`. The bus is generically typed, so the return type matches the registered query handler result type.
- Raises `KeyError` when no handler is registered for the query type.

```python
bus = RegistryQueryBus()
bus.register(GetBalanceQuery, GetBalanceHandler(read_repo))

balance = await bus.ask(GetBalanceQuery(account_id="acc-1"))
# balance: BalanceResponse | None
```

### `TransactionalCommandBus`

- Decorator. Wraps dispatch in the `UnitOfWork` context manager (`async with unit_of_work`) and commits only when the command succeeds:
  - `Result.ok()` → commit (`__aexit__` receives no exception). If the commit raises, the exception propagates.
  - `Result.failed()` → rollback (`__aexit__` receives an exception); the same failed `Result` is returned, not raised. Writes made before the domain rejection are never persisted.
  - Exception from the inner bus → rollback, then re-raise.

```python
bus = TransactionalCommandBus(inner=registry_bus, unit_of_work=uow)
# Every dispatch runs inside: async with uow: inner.dispatch(command)
# A failed Result rolls the unit of work back and is returned to the caller.
```

### `DomainEventCoordinatorCommandBus`

- Decorator. Pairs a `CommandBus` with a `DomainEventBus` (typically `DeferredDomainEventBus`): after a successful dispatch (`result.is_ok`) it calls `event_bus.dispatch()`, delivering every event deferred during the command; on failure or an exception it calls `event_bus.discard()` instead — a rolled-back command must never leak events to subscribers. An exception is re-raised after discarding.

```python
bus = DomainEventCoordinatorCommandBus(inner=registry_bus, event_bus=deferred_bus)
```

### `DeferredDomainEventBus`

- Concrete `DomainEventBus` implementation. `subscribe(event_type, handler)` registers a handler; `publish(events)` buffers events (keyed by `event.id`) in a `ContextVar` instead of dispatching immediately; `dispatch()` takes the buffered events, clears the buffer and delivers them to the handlers subscribed to each event's exact class; `discard()` clears the buffer without dispatching.
- The buffer lives in the current `contextvars` context. Each asyncio task runs in a copy of its parent's context, so concurrent dispatches (each in its own task) never share a buffer, and one instance can be built once and reused. Consequences:
  - Events published from a child task (e.g. a `save` inside `asyncio.gather` or `create_task`) land in that task's copy and are never dispatched by the parent.
  - Without a coordination step nothing calls `dispatch()`: handlers never run, and the events stay buffered in that context — a later dispatch in the same task delivers them.
  - Events published while `dispatch()` runs (a domain event handler that saves an aggregate) are not delivered in that call; they stay buffered, and the next command in that context delivers them inside its own transaction (or discards them if it fails). See [python-seedwork#139](https://github.com/aseguragonzalez/python-seedwork/issues/139).
  - A child task starts with a reference to its parent's buffer: leftover events in the parent context are delivered by every child task's `dispatch()` (e.g. twice under `asyncio.gather(bus.dispatch(), bus.dispatch())`). See [python-seedwork#139](https://github.com/aseguragonzalez/python-seedwork/issues/139).
- Typically wrapped by `DomainEventPublishingRepository` (as the `event_bus` it publishes into) and paired with `DomainEventCoordinatorCommandBus` (or `CommandBusBuilder.with_domain_event_coordination`) so events only reach handlers once the command has succeeded; with `with_transaction` declared before it, they run before the commit.

### `DomainEventPublishingRepository[TId, TAggregate]`

- Decorator. Reads `aggregate.domain_events` and calls `event_bus.publish(aggregate.domain_events)` after every `save` (only when there are events to publish). `delete_by_id` and `find_by_id` delegate without side effects. Constructor: `(inner: Repository[TId, TAggregate], event_bus: DomainEventBusPublisher)` — both positional or keyword, but the keyword name is `event_bus`, not `publisher`.

```python
repo = DomainEventPublishingRepository(inner=SqlAlchemyBankAccountRepository(), event_bus=event_bus)

account = BankAccount.open(
    id=BankAccountId("acc-1"),
    owner_id=UserId("user-1"),
    initial_balance=Money(amount=100.0, currency="EUR"),
)
await repo.save(account)
# inner.save is called first, then event_bus.publish(account.domain_events)
```

- It publishes whatever `domain_events` the saved instance carries. The inner repository must store the aggregate without them (load it through `reconstitute`); one that stores the instance as is — like `InMemoryRepository` — returns the old events on the next `find_by_id`, and the next `save` publishes them again.

### `CommandBusBuilder`

- Constructor: `(registry: RegistryCommandBus)` — the registry is the innermost bus in the stack, not created implicitly.
- `.register(command_type, handler)` — wire handler on the underlying registry (last registration wins).
- `.with_transaction(unit_of_work)` — add `TransactionalCommandBus`.
- `.with_domain_event_coordination(event_bus)` — add `DomainEventCoordinatorCommandBus`.
- `.use(middleware: CommandBusMiddleware)` — add custom middleware; `CommandBusMiddleware` is `Callable[[CommandBus], CommandBus]` (exported from `seedwork.application`).
- `.build() -> CommandBus` — return assembled bus.
- Declaration order = stack order; first declared = outermost. Declare `with_transaction` before `with_domain_event_coordination`, so domain event handlers run inside the transaction.

```python
bus = (
    CommandBusBuilder(RegistryCommandBus())
    .register(OpenAccountCommand, OpenAccountHandler(repo))
    .register(DepositMoneyCommand, DepositMoneyHandler(repo))
    .with_transaction(unit_of_work)
    .with_domain_event_coordination(event_bus)
    .build()
)

result = await bus.dispatch(DepositMoneyCommand(account_id="acc-1", amount=50.0, currency="EUR"))
```

### `QueryBusBuilder`

- Constructor: `(registry: RegistryQueryBus)` — same rationale as `CommandBusBuilder`.
- `.register(query_type, handler)` — wire handler.
- `.use(middleware: QueryBusMiddleware)` — add custom middleware; `QueryBusMiddleware` is `Callable[[QueryBus], QueryBus]`.
- `.build() -> QueryBus` — return assembled bus.

```python
bus = (
    QueryBusBuilder(RegistryQueryBus())
    .register(GetBalanceQuery, GetBalanceHandler(read_repo))
    .build()
)

balance = await bus.ask(GetBalanceQuery(account_id="acc-1"))
```

### Outbox family

Implements the [transactional outbox pattern](https://microservices.io/patterns/data/transactional-outbox.html) so integration events and background tasks are persisted in the same transaction as the aggregate change, then delivered by a separate relay process — avoiding dual-write inconsistency between the domain change and the side effect.

- `IntegrationEventOutboxRecord` — frozen, keyword-only dataclass: `id`, `event: IntegrationEvent[Any]`, `status: OutboxStatus`, `attempts: int`, `created_at: datetime`, `last_error: str | None`, `published_at: datetime | None`.
- `OutboxStatus` — `Literal["pending", "published", "failed"]`.
- `IntegrationEventOutboxRepository` — Protocol: `save(event)`, `find_pending(limit=100) -> Sequence[IntegrationEventOutboxRecord]`, `mark_as_published(id)`, `mark_as_failed(id, error)`. Implement against your persistence layer; `save` writes through the unit of work's session, so the record commits or rolls back with the aggregate. The publisher only calls `save`; atomicity is the repository's.
- `OutboxIntegrationEventPublisher` — `IntegrationEventPublisher` implementation that writes to an `IntegrationEventOutboxRepository` instead of publishing directly — pair it with a separate relay/worker that reads `find_pending`, delivers, then calls `mark_as_published`/`mark_as_failed`.
- `TaskOutboxRecord` / `TaskOutboxStatus` (`Literal["pending", "delivered", "failed"]`) / `TaskOutboxRepository` / `OutboxTaskScheduler` — the same pattern for `BackgroundTask` scheduling instead of integration events.

```python
publisher = OutboxIntegrationEventPublisher(repository=my_outbox_repository)
# publisher.publish(events) persists each event as "pending" instead of delivering it directly
```

---

## Testing layer

Exported from `seedwork.testing`, not the top-level `seedwork` package. For use in consumer tests only — never import it from production code. Every in-memory implementation has a matching `*Spy` structural `Protocol` documenting the shape consumers can assert against: an `all`/`published`/`scheduled` collection plus a `reset()` method. `RepositorySpy`, `IntegrationEventPublisherSpy`, and `TaskSchedulerSpy` are `@runtime_checkable`; `IntegrationEventOutboxRepositorySpy` and `TaskOutboxRepositorySpy` are plain `Protocol`s (no `isinstance()` checks against them).

### `InMemoryRepository[TId, TAggregate]` / `RepositorySpy`

- Generic in-memory `Repository` implementation backed by a plain `dict`. Intended for handler unit tests. It stores the aggregate as saved, `domain_events` included, so behind `DomainEventPublishingRepository` the next command re-publishes them; a composition root needs a repository that stores state only (see `examples/bank_account/infrastructure/in_memory_bank_account_repository.py`).
- Satisfies the `Repository[TId, TAggregate]` Protocol structurally — no inheritance declaration needed.
- All three `Repository` methods (`find_by_id`, `save`, `delete_by_id`) are `async` and match the contract exactly. Adds `all` (a `Sequence[TAggregate]` snapshot of the store) and `reset()`.

```python
repo: InMemoryRepository[BankAccountId, BankAccount] = InMemoryRepository()
await repo.save(account)
found = await repo.find_by_id(BankAccountId("acc-1"))
```

### `InMemoryIntegrationEventPublisher` / `IntegrationEventPublisherSpy`

- In-memory `IntegrationEventPublisher`. `publish(events)` appends to an internal list; `published` exposes a `Sequence[IntegrationEvent[Any]]` snapshot; `reset()` clears it.

### `InMemoryTaskScheduler` / `TaskSchedulerSpy`

- In-memory `TaskScheduler`. `schedule(task)` appends to an internal list (`scheduled` exposes the snapshot). `register(task_type, handler)` wires a `TaskHandler` per task type; `execute_scheduled()` drains the queue, invoking the registered handler for each task's `type` (silently skipping tasks with no registered handler). `reset()` clears the queue.

### `InMemoryIntegrationEventOutboxRepository` / `IntegrationEventOutboxRepositorySpy`

- In-memory `IntegrationEventOutboxRepository`. `save` stores a new `"pending"` `IntegrationEventOutboxRecord`; `find_pending`/`mark_as_published`/`mark_as_failed` implement the outbox contract in memory. `all` exposes every record regardless of status; `reset()` clears the store.

### `InMemoryTaskOutboxRepository` / `TaskOutboxRepositorySpy`

- Same pattern as `InMemoryIntegrationEventOutboxRepository`, for `TaskOutboxRepository`/`TaskOutboxRecord`/`TaskOutboxStatus`.
