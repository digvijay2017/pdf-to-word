from dataclasses import dataclass
from typing import Literal, Self

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MEGABYTE = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    max_bytes: int
    max_pages: int
    #: Documents an hour for each address, and at the same time; None is no limit.
    per_hour: int | None
    at_once: int | None


class Settings(BaseSettings):
    """Read from EDITABLE_MODE, EDITABLE_TOKEN, EDITABLE_WEB_ORIGIN and EDITABLE_THREADS."""

    model_config = SettingsConfigDict(env_prefix="EDITABLE_")

    #: "private" is for another application, with a token; "public" is for visitors.
    mode: Literal["private", "public"] = "private"
    token: SecretStr | None = None
    #: A website at another address that may call from a browser; only for development.
    web_origin: str | None = None
    #: Processors for one document; 0 is half of what the computer has, but at most 4.
    threads: int = 0

    @field_validator("token", mode="before")
    @classmethod
    def _without_ends(cls, token: object) -> object:
        # Read from a file, a token often ends with a new line.
        return token.strip() if isinstance(token, str) else token

    @model_validator(mode="after")
    def _private_has_a_token(self) -> Self:
        if self.mode == "private" and not (self.token and self.token.get_secret_value()):
            raise ValueError("EDITABLE_TOKEN is needed in private mode")
        return self

    @property
    def limits(self) -> Limits:
        if self.mode == "private":
            return Limits(40 * MEGABYTE, 100, None, None)
        return Limits(10 * MEGABYTE, 20, 20, 2)
