"""DI-9: keys come from the environment first, then a gitignored .env; they are never exposed."""

import logging

import pytest

from stockwatch.credentials import MissingCredentialError, Secret, load_api_key, redact

KEY = "sk_live_ABC123xyz"


def test_key_from_env_preferred_over_dotenv(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text("MASSIVE_API_KEY=from_dotenv\n")
    secret = load_api_key("MASSIVE_API_KEY", environ={"MASSIVE_API_KEY": KEY}, dotenv_path=dotenv)
    assert secret.reveal() == KEY


def test_key_from_dotenv_when_env_missing(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text('# comment\n\nOTHER=1\nMASSIVE_API_KEY="from_dotenv"\n')
    secret = load_api_key("MASSIVE_API_KEY", environ={}, dotenv_path=dotenv)
    assert secret.reveal() == "from_dotenv"


def test_blank_env_value_falls_back_to_dotenv(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text("MASSIVE_API_KEY=from_dotenv\n")
    secret = load_api_key("MASSIVE_API_KEY", environ={"MASSIVE_API_KEY": "  "}, dotenv_path=dotenv)
    assert secret.reveal() == "from_dotenv"


def test_missing_key_raises_without_network(tmp_path):
    # The conftest socket block would turn any network attempt into a RuntimeError instead.
    with pytest.raises(MissingCredentialError, match="MASSIVE_API_KEY"):
        load_api_key("MASSIVE_API_KEY", environ={}, dotenv_path=tmp_path / "absent.env")


def test_missing_key_error_names_sources_but_no_value(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text("MASSIVE_API_KEY=\n")
    with pytest.raises(MissingCredentialError) as exc:
        load_api_key("MASSIVE_API_KEY", environ={}, dotenv_path=dotenv)
    assert ".env" in str(exc.value)


def test_key_redacted_in_repr_and_str():
    secret = Secret(KEY)
    assert KEY not in repr(secret)
    assert KEY not in str(secret)
    assert KEY not in f"{secret}"


def test_key_redacted_in_urls():
    secret = Secret(KEY)
    url = f"https://api.massive.com/v2/aggs/grouped?adjusted=false&apiKey={KEY}"
    cleaned = redact(url, secret)
    assert KEY not in cleaned
    assert "apiKey=***" in cleaned


def test_key_redacted_in_logs(caplog):
    secret = Secret(KEY)
    log = logging.getLogger("stockwatch.test")
    with caplog.at_level(logging.INFO):
        log.info("calling with %s", secret)
    assert KEY not in caplog.text


def test_redact_ignores_empty_secret():
    assert redact("unchanged text", Secret("")) == "unchanged text"


def test_dotenv_export_prefix_supported(tmp_path):
    dotenv = tmp_path / ".env"
    dotenv.write_text("export MASSIVE_API_KEY=exported_value\n")
    assert load_api_key("MASSIVE_API_KEY", environ={}, dotenv_path=dotenv).reveal() == "exported_value"


def test_redact_handles_url_encoded_key():
    secret = Secret("ab+c/d=")
    assert redact("https://x?apikey=ab%2Bc%2Fd%3D&y=1", secret) == "https://x?apikey=***&y=1"
