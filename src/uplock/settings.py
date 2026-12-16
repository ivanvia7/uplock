"""Settings read once from the environment, so no code reads os.environ on its own."""

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Every knob uplock has; set one with an UPLOCK_ env var."""

    model_config = SettingsConfigDict(env_prefix="UPLOCK_")

    pypi_timeout_seconds: float = Field(default=10.0, gt=0)
    github_token: SecretStr | None = None
