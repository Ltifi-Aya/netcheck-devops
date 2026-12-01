import socket

import pytest

from app.checks import diagnose, dns_step


@pytest.fixture
def open_port():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    yield server.getsockname()[1]
    server.close()


@pytest.fixture
def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_dns_adresse_ip_directe():
    result = dns_step("127.0.0.1", 80)
    assert result["ok"] is True and result["ip"] == "127.0.0.1"


def test_dns_nom_inexistant():
    result = dns_step("nexistepas.invalid", 80)
    assert result["ok"] is False and "introuvable" in result["detail"]


def test_diagnostic_s_arrete_au_dns():
    result = diagnose("nexistepas.invalid", 80, timeout=1)
    assert result["up"] is False
    assert result["failed_step"] == "dns"
    assert [s["step"] for s in result["steps"]] == ["dns"]


def test_diagnostic_port_ferme(closed_port):
    result = diagnose("127.0.0.1", closed_port, timeout=1)
    assert result["up"] is False
    assert result["failed_step"] == "tcp"
    assert [s["step"] for s in result["steps"]] == ["dns", "tcp"]
    assert result["error"].startswith("TCP")


def test_diagnostic_tout_va_bien(open_port):
    result = diagnose("127.0.0.1", open_port, timeout=1)
    assert result["up"] is True
    assert result["failed_step"] is None
    assert all(s["ok"] for s in result["steps"])
    assert result["latency_ms"] >= 0