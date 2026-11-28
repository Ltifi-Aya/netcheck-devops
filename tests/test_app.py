import socket

import pytest

from app import create_app
from app.storage import MemoryStore


@pytest.fixture
def listening_port():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    yield server.getsockname()[1]
    server.close()


@pytest.fixture
def client(listening_port):
    app = create_app(store=MemoryStore(), targets=f"local=127.0.0.1:{listening_port}")
    app.config["TESTING"] = True
    return app.test_client()


def test_health(client):
    assert client.get("/health").get_json() == {"status": "ok"}


def test_api_checks_and_history(client):
    data = client.get("/api/checks").get_json()
    assert data[0]["name"] == "local" and data[0]["up"] is True
    history = client.get("/api/history/local").get_json()
    assert len(history) == 1


def test_metrics(client):
    body = client.get("/metrics").get_data(as_text=True)
    assert 'netcheck_target_up{target="local"} 1' in body


def test_dashboard(client):
    page = client.get("/").get_data(as_text=True)
    assert "NetCheck" in page and "UP" in page
