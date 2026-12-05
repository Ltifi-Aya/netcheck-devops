import socket

import pytest

from app import create_app
from app.storage import MemoryStore


@pytest.fixture
def app_and_port():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(5)
    port = server.getsockname()[1]
    clock = {"t": 1000.0}  # fausse horloge, qu'on avance à la main
    app = create_app(store=MemoryStore(), targets=f"local=127.0.0.1:{port}", clock=lambda: clock["t"])
    yield app.test_client(), server, clock
    server.close()


def test_api_incidents_et_slo(app_and_port):
    client, server, clock = app_and_port
    client.get("/api/checks")            # en ligne
    server.close()                       # la cible tombe
    clock["t"] = 1100.0
    client.get("/api/checks")            # incident ouvert
    clock["t"] = 1200.0

    [incident] = client.get("/api/incidents").get_json()
    assert incident["name"] == "local" and incident["end"] is None and incident["step"] == "tcp"

    [report] = client.get("/api/slo").get_json()
    assert report["windows"]["24h"]["downtime_s"] == 100
    assert report["windows"]["24h"]["availability"] == 50.0

    body = client.get("/metrics").get_data(as_text=True)
    assert 'netcheck_availability_percent{target="local",window="24h"}' in body