"""Shared fixtures: a throwaway database and no real network."""

import json
import socket
from pathlib import Path

import pytest

from app.seed import seed

FIXTURES = Path(__file__).parent / "fixtures"
PUBLIC_IP = "93.184.216.34"


@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    seed()


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    """Names resolve to a public address unless listed; literal IPs resolve to themselves."""
    private = {"localhost": "127.0.0.1", "intranet.test": "10.0.0.5"}

    def getaddrinfo(host, port, *args, **kwargs):
        if host[0].isdigit() or ":" in host:
            ip = host
        else:
            ip = private.get(host, PUBLIC_IP)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture
def sample_html() -> str:
    return (FIXTURES / "sample.html").read_text(encoding="utf-8")


@pytest.fixture
def psi_json() -> dict:
    return json.loads((FIXTURES / "psi.json").read_text(encoding="utf-8"))
