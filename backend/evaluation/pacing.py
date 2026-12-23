"""Wait for a busy provider without letting its limits or outages distort the measurement."""

from __future__ import annotations

import time
from collections.abc import Callable

from .scoring import Outcome

#: Failures that say something about the service, and nothing about how well the model reads.
PROVIDER_BUSY = frozenset({"model_rate_limited", "model_unavailable"})
#: Seconds to wait before each new attempt. Per-minute limits have cleared after the second.
RETRY_WAITS = (20.0, 65.0, 65.0)


class ProviderBusyError(RuntimeError):
    """The provider keeps refusing, so going on would measure the service instead of the model."""


def patiently(
    attempt: Callable[[], Outcome], wait: Callable[[float], None] = time.sleep
) -> Outcome:
    """Repeat an attempt while the provider is busy. Any other outcome, good or bad, is a result."""
    for seconds in RETRY_WAITS:
        outcome = attempt()
        if outcome.error not in PROVIDER_BUSY:
            return outcome
        wait(seconds)
    outcome = attempt()
    if outcome.error in PROVIDER_BUSY:
        raise ProviderBusyError(outcome.error)
    return outcome
