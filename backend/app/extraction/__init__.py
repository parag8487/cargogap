"""Reading terms from documents, by wording rules or by a configured model."""

import os

# Contract work should not announce itself: no start-up banner and no daily version request.
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("PYDANTIC_AI_NO_VERSION_CHECK", "1")
