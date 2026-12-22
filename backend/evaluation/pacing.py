"""Stay inside a provider's rate limits without letting them distort the measurement."""

from __future__ import annotations

import time
from collections.abc import Callable

from .scoring import Outcome

RATE_LIMITED = "model_rate_limited"
#: Seconds to wait before each new attempt. Per-minute limits have cleared after the second.
RETRY_WAITS = (20.0, 65.0, 65.0)


class QuotaExhaustedError(RuntimeError):
    """The provider keeps refusing, so going on would measure its quota instead of the model."""


def patiently(
    attempt: Callable[[], Outcome], wait: Callable[[float], None] = time.sleep
) -> Outcome:
    """Repeat an attempt while it is rate limited. Any other outcome, good or bad, is a result."""
    for seconds in RETRY_WAITS:
        outcome = attempt()
        if outcome.error != RATE_LIMITED:
            return outcome
        wait(seconds)
    outcome = attempt()
    if outcome.error == RATE_LIMITED:
        raise QuotaExhaustedError
    return outcome
