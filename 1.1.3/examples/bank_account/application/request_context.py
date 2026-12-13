from __future__ import annotations

from contextvars import ContextVar

# Set once per operation by the entry point (HTTP handler, subscriber, worker, cron), from the
# incoming correlation ID or a new one. No default: reading it before the entry point set it
# raises LookupError instead of minting a different ID for each event or task of one chain.
correlation_id: ContextVar[str] = ContextVar("correlation_id")
