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


def test_dns_blocked_in_tests():
    with pytest.raises(RuntimeError, match="network disabled in tests"):
        socket.getaddrinfo("api.massive.com", 443)


KEY_PATTERNS = [
    r"apiKey=[A-Za-z0-9_]{12,}",
    r"apikey=[A-Za-z0-9_]{12,}",
    r"Bearer [A-Za-z0-9_]{20,}",
    r"MASSIVE_API_KEY=[A-Za-z0-9_]{8,}",
    r"ALPHAVANTAGE_API_KEY=[A-Za-z0-9_]{8,}",
]


FIXTURE_VALUES = ("sk_live_ABC123xyz", "AVKEY987654", "from_dotenv", "exported_value")


def test_tracked_files_contain_no_key_like_strings():
    import re

    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    offenders = []
    for rel in tracked:
        path = ROOT / rel
        if path.suffix in {".lock", ".gz", ".zip"} or not path.is_file():
            continue
        text = path.read_text(errors="ignore")
        for pattern in KEY_PATTERNS:
            for match in re.finditer(pattern, text):
                if any(f in match.group(0) for f in FIXTURE_VALUES):
                    continue  # documented test fixtures, not real keys
                offenders.append((rel, match.group(0)[:24]))
    assert offenders == []
