"""Session-wide guard: no test may open a network connection.

This exists because one test once reached NEPSE for real (it called the fetch
stage without injecting a fake). Every test in this directory runs under this
autouse fixture, and there is deliberately no way to opt out.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest

BLOCKED_MESSAGE = "network blocked in tests"


def _blocked(*args: object, **kwargs: object) -> None:
    raise RuntimeError(BLOCKED_MESSAGE)


@pytest.fixture(autouse=True, scope="session")
def block_all_network_connections() -> Iterator[None]:
    """Replace the socket connect entry points for the whole session."""
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_create_connection = socket.create_connection

    socket.socket.connect = _blocked  # type: ignore[method-assign]
    socket.socket.connect_ex = _blocked  # type: ignore[method-assign]
    socket.create_connection = _blocked  # type: ignore[assignment]
    try:
        yield
    finally:
        socket.socket.connect = original_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = original_connect_ex  # type: ignore[method-assign]
        socket.create_connection = original_create_connection  # type: ignore[assignment]
