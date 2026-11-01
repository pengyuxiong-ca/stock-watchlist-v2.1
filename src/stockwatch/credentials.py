"""API credential loading and redaction (DECISIONS DI-9).

Keys are read from the process environment first, then from a gitignored ``.env``
file. They are wrapped in :class:`Secret` so that repr/str/logging never expose them.
"""

from __future__ import annotations

import os
import urllib.parse
from collections.abc import Mapping
from pathlib import Path

DEFAULT_DOTENV = Path(".env")
_MASK = "***"


class MissingCredentialError(RuntimeError):
    """Raised when a required credential is absent; never triggers a network call."""


class Secret:
    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __repr__(self) -> str:
        return f"Secret('{_MASK}')"

    __str__ = __repr__

    def __format__(self, _spec: str) -> str:
        return repr(self)


def _read_dotenv(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip().removeprefix("export ").strip()
        values[key] = value.strip().strip("'\"")
    return values


def load_api_key(
    name: str,
    *,
    environ: Mapping[str, str] | None = None,
    dotenv_path: Path | None = None,
) -> Secret:
    env = os.environ if environ is None else environ
    value = (env.get(name) or "").strip()
    path = DEFAULT_DOTENV if dotenv_path is None else dotenv_path
    if not value:
        value = _read_dotenv(path).get(name, "").strip()
    if not value:
        raise MissingCredentialError(
            f"{name} is not set: export it or add it to {path} (gitignored; see .env.example)"
        )
    return Secret(value)


def redact(text: str, *secrets: Secret) -> str:
    for secret in secrets:
        value = secret.reveal()
        if value:
            for form in {value, urllib.parse.quote(value, safe=""), urllib.parse.quote_plus(value)}:
                text = text.replace(form, _MASK)
    return text
