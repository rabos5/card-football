"""Shared fixtures: a real uvicorn server on a free local port."""

import socket
import threading
import time
from collections.abc import Iterator

import pytest
import requests
import uvicorn


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture(scope="session")
def server_url() -> Iterator[str]:
    port = free_port()
    config = uvicorn.Config(
        "app.main:app", host="127.0.0.1", port=port, log_level="warning"
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if requests.get(f"{url}/healthz", timeout=0.5).ok:
                break
        except requests.RequestException:
            time.sleep(0.1)
    else:
        raise RuntimeError("server did not start")
    yield url
    server.should_exit = True
    thread.join(timeout=5)
