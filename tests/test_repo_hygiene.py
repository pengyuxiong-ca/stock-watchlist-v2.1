"""Repository hygiene: tests run offline, and vendor data / credentials are never committed (DI-9)."""

import socket
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_sockets_blocked_in_tests():
    with pytest.raises(RuntimeError, match="network disabled in tests"):
        socket.create_connection(("127.0.0.1", 9), timeout=0.1)


@pytest.mark.parametrize(
    "path",
    [".env", ".env.local", "data/prices.json", "archive/massive/x.json.gz", "outputs/report.md"],
)
def test_gitignore_excludes_data_archive_env(path):
    result = subprocess.run(
        ["git", "check-ignore", "-q", path], cwd=ROOT, capture_output=True
    )
    assert result.returncode == 0, f"{path} must be gitignored"


def test_env_example_is_not_ignored():
    result = subprocess.run(
        ["git", "check-ignore", "-q", ".env.example"], cwd=ROOT, capture_output=True
    )
    assert result.returncode == 1
