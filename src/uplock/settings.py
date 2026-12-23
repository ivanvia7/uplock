"""Settings read once from the environment, so no code reads os.environ on its own."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every knob uplock has; set one with an UPLOCK_ env var."""

    model_config = SettingsConfigDict(env_prefix="UPLOCK_")

    pypi_timeout_seconds: float = Field(default=10.0, gt=0)
    github_token: SecretStr | None = None
    github_repository: str = ""

    anthropic_api_key: SecretStr | None = None
    claude_model: str = "claude-opus-5-6"
    claude_max_tokens: int = Field(default=16_000, gt=0)
    changelog_max_chars: int = Field(default=20_000, gt=0)
