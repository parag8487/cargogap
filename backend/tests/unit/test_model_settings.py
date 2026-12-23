"""The application only ever uses its own model configuration."""

import subprocess
import sys

import pytest
from pydantic import SecretStr

from app.config import REPOSITORY_ROOT, LlmProvider, Settings
from app.extraction.models import model_factory

DECOYS = {
    "OPENAI_API_KEY": "decoy",
    "OPENAI_BASE_URL": "https://decoy.invalid/v1",
    "ANTHROPIC_API_KEY": "decoy",
    "ANTHROPIC_AUTH_TOKEN": "decoy",
    "ANTHROPIC_BASE_URL": "https://decoy.invalid",
}


def configured(provider: LlmProvider, base_url: str | None = None) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_provider=provider,
        llm_model="some-model",
        llm_api_key=SecretStr("own-key"),
        llm_base_url=base_url,
    )


@pytest.fixture(autouse=True)
def _decoys(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in DECOYS.items():
        monkeypatch.setenv(name, value)


def test_other_tools_keys_do_not_enable_live_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("PROVIDER", "MODEL", "API_KEY", "BASE_URL"):
        monkeypatch.delenv(f"CARGOGAP_LLM_{name}", raising=False)
    settings = Settings(_env_file=None)  # type: ignore[call-arg]

    assert settings.llm_configured is False
    assert model_factory(settings) is None


@pytest.mark.parametrize(
    ("provider", "expected"),
    [
        (LlmProvider.OPENAI, "https://api.openai.com/v1/"),
        (LlmProvider.ANTHROPIC, "https://api.anthropic.com"),
    ],
)
def test_default_endpoint_ignores_the_environment(provider: LlmProvider, expected: str) -> None:
    build_model = model_factory(configured(provider))

    assert build_model is not None
    model = build_model()
    assert str(model.base_url) == expected
    assert model.client.api_key == "own-key"  # type: ignore[attr-defined]


def test_a_compatible_endpoint_can_be_configured() -> None:
    build_model = model_factory(configured(LlmProvider.OPENAI, "http://127.0.0.1:1234/v1"))

    assert build_model is not None
    assert str(build_model().base_url) == "http://127.0.0.1:1234/v1/"


def test_the_key_is_not_visible_when_settings_are_printed() -> None:
    assert "own-key" not in repr(configured(LlmProvider.OPENAI))


def test_the_example_environment_file_is_a_working_configuration() -> None:
    settings = Settings(_env_file=REPOSITORY_ROOT / ".env.example")  # type: ignore[call-arg]

    assert settings.llm_configured is False
    assert settings.reviewer_name == "Local reviewer"


@pytest.mark.parametrize("scheme", ["postgres", "postgresql"])
def test_a_hosting_platforms_database_address_is_accepted(scheme: str) -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        database_url=f"{scheme}://app@db.internal:5432/app?sslmode=require",
    )

    assert settings.database_url == (
        "postgresql+psycopg://app@db.internal:5432/app?sslmode=require"
    )


def test_a_server_with_a_model_starts_without_loading_the_provider_libraries() -> None:
    """They take seconds to load, and a sleeping demo starts again for every new visitor."""
    script = (
        "import sys\n"
        "from app.config import Settings\n"
        "from app.main import create_app\n"
        "app = create_app(Settings(_env_file=None, llm_provider='openai', llm_model='some-model',"
        " llm_api_key='own-key'))\n"
        "print(app.state.live_reader.model_name, 'pydantic_ai' in sys.modules)\n"
    )

    started = subprocess.run(  # noqa: S603  # fixed script
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )

    assert started.stdout.split() == ["some-model", "False"]
