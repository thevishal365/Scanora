import socket

import pytest
from google import genai

from env_loader import load_scanora_env


def test_unmocked_provider_client_fails_before_initializing():
    with pytest.raises(AssertionError, match="Provider initialization is disabled"):
        genai.Client()


def test_offline_suite_blocks_external_dns_and_allows_loopback():
    with pytest.raises(AssertionError, match="Outbound network is disabled"):
        socket.getaddrinfo("192.0.2.1", 443, flags=socket.AI_NUMERICHOST)
    assert socket.getaddrinfo("127.0.0.1", 80, flags=socket.AI_NUMERICHOST)


def test_offline_suite_prevents_loading_real_provider_configuration(monkeypatch):
    import os

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    load_scanora_env()
    assert "GEMINI_API_KEY" not in os.environ
