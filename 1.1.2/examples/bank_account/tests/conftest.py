from __future__ import annotations

from collections.abc import Iterator

import pytest
from bank_account.application.request_context import correlation_id


@pytest.fixture(autouse=True)
def entry_point_correlation_id() -> Iterator[None]:
    # Each test plays the entry point, which sets the correlation ID once per operation.
    token = correlation_id.set("test-correlation-id")
    yield
    correlation_id.reset(token)
