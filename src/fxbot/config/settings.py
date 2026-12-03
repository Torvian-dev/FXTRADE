"""Typed settings loaded from environment variables (and an optional .env file).

Safety: the practice environment is the default. Selecting ``OANDA_ENV=live`` is
refused unless ``ALLOW_LIVE_TRADING=true`` is also set explicitly.
"""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OandaEnv(StrEnum):
    PRACTICE = "practice"
    LIVE = "live"


_REST_URLS = {
    OandaEnv.PRACTICE: "https://api-fxpractice.oanda.com",
    OandaEnv.LIVE: "https://api-fxtrade.oanda.com",
}
_STREAM_URLS = {
    OandaEnv.PRACTICE: "https://stream-fxpractice.oanda.com",
    OandaEnv.LIVE: "https://stream-fxtrade.oanda.com",
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    oanda_env: OandaEnv = OandaEnv.PRACTICE
    oanda_api_token: SecretStr | None = None
    oanda_account_id: str | None = None
    allow_live_trading: bool = False

    data_dir: Path = Field(default=Path("data"), validation_alias="FXBOT_DATA_DIR")

    # Coinbase Advanced Trade (crypto bot). View + Trade permissions only, never Transfer.
    coinbase_api_key_name: str | None = None
    coinbase_api_private_key: SecretStr | None = None

    # Pydantic surfaces this as a ValidationError (a ValueError subclass) at construction.
    @model_validator(mode="after")
    def _guard_live(self) -> Settings:
        if self.oanda_env is OandaEnv.LIVE and not self.allow_live_trading:
            raise ValueError(
                "OANDA_ENV=live requires ALLOW_LIVE_TRADING=true. "
                "The bot runs on the practice account by default."
            )
        return self

    @property
    def oanda_rest_url(self) -> str:
        return _REST_URLS[self.oanda_env]

    @property
    def oanda_stream_url(self) -> str:
        return _STREAM_URLS[self.oanda_env]

    def require_coinbase_credentials(self) -> tuple[str, str]:
        if not self.coinbase_api_key_name or not self.coinbase_api_private_key:
            raise ValueError(
                "Missing required setting(s): COINBASE_API_KEY_NAME, COINBASE_API_PRIVATE_KEY"
            )
        return self.coinbase_api_key_name, self.coinbase_api_private_key.get_secret_value()

    def require_oanda_credentials(self) -> tuple[str, str]:
        """Return (token, account_id), or raise a clear error if either is missing."""
        missing = [
            name
            for name, value in (
                ("OANDA_API_TOKEN", self.oanda_api_token),
                ("OANDA_ACCOUNT_ID", self.oanda_account_id),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"Missing required setting(s): {', '.join(missing)}")
        assert self.oanda_api_token is not None and self.oanda_account_id is not None
        return self.oanda_api_token.get_secret_value(), self.oanda_account_id
