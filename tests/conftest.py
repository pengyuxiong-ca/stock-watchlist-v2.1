"""Shared test setup. Every test runs offline: outbound sockets are blocked."""

import socket

import pytest


def _blocked(*_args, **_kwargs):
    raise RuntimeError("network disabled in tests")


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    monkeypatch.setattr(socket, "create_connection", _blocked)
    monkeypatch.setattr(socket, "getaddrinfo", _blocked)
    monkeypatch.setattr(socket.socket, "connect", _blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", _blocked)
