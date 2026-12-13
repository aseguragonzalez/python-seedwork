# python-seedwork — Documentation

This package provides DDD and Hexagonal Architecture building blocks for Python applications.

## Contents

- [Getting started](getting-started.md) — Step-by-step guide: install, define a domain model, handle commands, wire buses.
- [Component reference](component-reference.md) — Every abstract class, protocol, and infrastructure component.
- [Coding standards](coding-standards.md) — Conventions aligned with DDD and Clean Architecture, with do/don't guidelines.
- [Architecture](architecture.md) — Service building blocks: API, database, subscriber, publisher, worker, outbox, observability.
- [Best practices](best-practices.md) — Design rules for domain components, application layer contracts, and event/task selection.

## Complete working example

A complete, tested bounded context:

- **[examples/bank_account/](examples/bank_account/)** — domain (aggregate root, value object, domain events, repository port, one module per error), application (one folder per use case with its command or query and handler, a domain event handler that publishes an integration event and schedules a background task), infrastructure (in-memory repository and unit of work), the composition root and tests. Use it as a reference when building a new bounded context.

## Quick links

- [Domain layer](component-reference.md#domain-layer) — Entity, AggregateRoot, ValueObject, DomainEvent, Repository, UnitOfWork, Errors.
- [Application layer](component-reference.md#application-layer) — Commands, Queries, Result, Domain Events, Integration Events, Background Tasks, Validation.
- [Infrastructure layer](component-reference.md#infrastructure-layer) — Bus implementations, decorators, builders, outbox.
- [Testing layer](component-reference.md#testing-layer) — In-memory doubles from `seedwork.testing`.
