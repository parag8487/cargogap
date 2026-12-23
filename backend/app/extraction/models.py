"""Build the configured model.

Keys and base URLs are always passed explicitly. The provider SDKs would otherwise fall back to
variables such as ``ANTHROPIC_BASE_URL``, which may belong to other tools on the machine.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError
from pydantic_ai.messages import ModelMessage, ModelResponse
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings

from app.config import LlmProvider, Settings

_DEFAULT_BASE_URLS = {
    LlmProvider.OPENAI: "https://api.openai.com/v1",
    LlmProvider.ANTHROPIC: "https://api.anthropic.com",
}
#: The SDKs would wait up to two minutes when a key has reached its limit. That is longer than a
#: run may take, so the reviewer would read about a slow model instead of the limit.
_NO_SDK_RETRIES = ModelSettings(max_retries=0)
#: Seconds to wait before each new attempt when the provider itself is failing.
_OUTAGE_WAITS = (0.5, 1.5)


class _RetryOutages(WrapperModel):
    """Try again when the provider is down or overloaded, and report every other failure at once."""

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        for seconds in _OUTAGE_WAITS:
            try:
                return await super().request(messages, model_settings, model_request_parameters)
            except ModelAPIError as error:
                if isinstance(error, ModelHTTPError) and error.status_code < 500:
                    raise
            await asyncio.sleep(seconds)
        return await super().request(messages, model_settings, model_request_parameters)


def model_factory(settings: Settings) -> Callable[[], Model] | None:
    """Return a constructor for the live model, or ``None`` when none is configured."""
    if not (settings.llm_provider and settings.llm_model and settings.llm_api_key):
        return None
    key = settings.llm_api_key.get_secret_value()
    base_url = settings.llm_base_url or _DEFAULT_BASE_URLS[settings.llm_provider]
    name = settings.llm_model
    if settings.llm_provider is LlmProvider.ANTHROPIC:
        return lambda: _RetryOutages(
            AnthropicModel(
                name,
                provider=AnthropicProvider(api_key=key, base_url=base_url),
                settings=_NO_SDK_RETRIES,
            )
        )
    return lambda: _RetryOutages(
        OpenAIChatModel(
            name,
            provider=OpenAIProvider(api_key=key, base_url=base_url),
            settings=_NO_SDK_RETRIES,
        )
    )
