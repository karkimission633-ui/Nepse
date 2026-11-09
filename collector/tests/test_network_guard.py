"""Proves the session guard blocks outgoing connections (see conftest.py)."""

from __future__ import annotations

import socket

import pytest
import requests

BLOCKED = "network blocked in tests"


def test_raw_socket_connect_is_blocked():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        with pytest.raises(RuntimeError, match=BLOCKED):
            sock.connect(("example.com", 80))


def test_socket_create_connection_is_blocked():
    with pytest.raises(RuntimeError, match=BLOCKED):
        socket.create_connection(("example.com", 80), timeout=1)


def test_requests_get_is_blocked_before_it_can_go_out():
    with pytest.raises(RuntimeError, match=BLOCKED):
        requests.get("http://example.com", timeout=1)
