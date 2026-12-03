import pytest
from pydantic import ValidationError

from fxbot.config import OandaEnv, Settings

pytestmark = pytest.mark.usefixtures("no_env")


def test_defaults_to_practice():
    s = Settings()
    assert s.oanda_env is OandaEnv.PRACTICE
    assert s.oanda_rest_url == "https://api-fxpractice.oanda.com"
    assert s.oanda_stream_url == "https://stream-fxpractice.oanda.com"


def test_live_refused_without_explicit_opt_in(monkeypatch):
    monkeypatch.setenv("OANDA_ENV", "live")
    with pytest.raises(ValidationError, match="ALLOW_LIVE_TRADING=true"):
        Settings()


@pytest.mark.parametrize("value", ["false", "0", "no"])
def test_live_refused_when_opt_in_is_false(monkeypatch, value):
    monkeypatch.setenv("OANDA_ENV", "live")
    monkeypatch.setenv("ALLOW_LIVE_TRADING", value)
    with pytest.raises(ValidationError, match="ALLOW_LIVE_TRADING=true"):
        Settings()


def test_allow_flag_alone_does_not_switch_to_live(monkeypatch):
    monkeypatch.setenv("ALLOW_LIVE_TRADING", "true")
    assert Settings().oanda_env is OandaEnv.PRACTICE


def test_live_allowed_with_both_flags(monkeypatch):
    monkeypatch.setenv("OANDA_ENV", "live")
    monkeypatch.setenv("ALLOW_LIVE_TRADING", "true")
    assert Settings().oanda_rest_url == "https://api-fxtrade.oanda.com"


def test_dotenv_cannot_bypass_live_guard(tmp_path):
    (tmp_path / ".env").write_text("OANDA_ENV=live\n")
    with pytest.raises(ValidationError, match="ALLOW_LIVE_TRADING=true"):
        Settings()


def test_missing_credentials_reported_by_name():
    with pytest.raises(ValueError, match="OANDA_API_TOKEN, OANDA_ACCOUNT_ID"):
        Settings().require_oanda_credentials()


def test_token_is_not_exposed_in_repr(monkeypatch):
    monkeypatch.setenv("OANDA_API_TOKEN", "super-secret-token")
    monkeypatch.setenv("OANDA_ACCOUNT_ID", "101-004-1-001")
    s = Settings()
    assert "super-secret-token" not in repr(s)
    assert s.require_oanda_credentials() == ("super-secret-token", "101-004-1-001")


def test_data_dir_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("FXBOT_DATA_DIR", str(tmp_path / "cache"))
    assert Settings().data_dir == tmp_path / "cache"
