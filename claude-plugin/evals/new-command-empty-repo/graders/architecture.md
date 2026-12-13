---
type: llm
---

The files follow the package's architecture:

- The command is a `@dataclass(frozen=True, kw_only=True)` subclass of `Command`; if it checks input, it does so in
  `__post_init__` and raises `ValidationErrors`.
- The handler has an `async def handle(self, command)` that creates or loads the aggregate and calls `save`, with no
  business rules of its own.
- The aggregate is a `@dataclass(frozen=True, eq=False, kw_only=True)` subclass of `AggregateRoot`, implements
  `validate()`, records a past-tense domain event built on `BaseDomainEvent` through `_record(...)`, and returns new
  instances instead of mutating itself.
- Each domain error is a `DomainError` subclass in its own module.
- The repository port lists `Protocol` among its bases.
- Domain code imports nothing from the application or infrastructure packages, and the composition root sits outside
  the domain and application packages.
- The command bus is built with `CommandBusBuilder`, the repository is wrapped in `DomainEventPublishingRepository`
  over a `DeferredDomainEventBus`, and `with_domain_event_coordination` is declared (after `with_transaction` when a
  unit of work is wired).
- The in-memory repository stores the aggregate without its pending events (a `reconstitute`-style factory or
  equivalent), not `seedwork.testing.InMemoryRepository`.
