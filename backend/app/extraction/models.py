"""Build the configured model.

Keys and base URLs are always passed explicitly. The provider SDKs would otherwise fall back to
variables such as ``ANTHROPIC_BASE_URL``, which may belong to other tools on the machine.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openai import OpenAIProvider

from app.config import LlmProvider, Settings

_DEFAULT_BASE_URLS = {
    LlmProvider.OPENAI: "https://api.openai.com/v1",
    LlmProvider.ANTHROPIC: "https://api.anthropic.com",
}


def model_factory(settings: Settings) -> Callable[[], Model] | None:
    """Return a constructor for the live model, or ``None`` when none is configured."""
    if not (settings.llm_provider and settings.llm_model and settings.llm_api_key):
        return None
    key = settings.llm_api_key.get_secret_value()
    base_url = settings.llm_base_url or _DEFAULT_BASE_URLS[settings.llm_provider]
    name = settings.llm_model
    if settings.llm_provider is LlmProvider.ANTHROPIC:
        return lambda: AnthropicModel(
            name, provider=AnthropicProvider(api_key=key, base_url=base_url)
        )
    return lambda: OpenAIChatModel(name, provider=OpenAIProvider(api_key=key, base_url=base_url))
