import socket

import pytest

from app.checks import parse_targets, tcp_check


def test_parse_targets_ok():
    assert parse_targets("web=10.0.0.1:80, dns=dns.local:53") == [
        {"name": "web", "host": "10.0.0.1", "port": 80},
        {"name": "dns", "host": "dns.local", "port": 53},
    ]


@pytest.mark.parametrize("raw", ["web", "web=10.0.0.1", "web=10.0.0.1:abc", "web=10.0.0.1:70000"])
def test_parse_targets_invalid(raw):
    with pytest.raises(ValueError):
        parse_targets(raw)


def test_tcp_check_up():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    port = server.getsockname()[1]
    try:
        result = tcp_check("127.0.0.1", port, timeout=1)
    finally:
        server.close()
    assert result["up"] is True
    assert result["latency_ms"] >= 0


def test_tcp_check_down():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # port libre : personne n'écoute
    result = tcp_check("127.0.0.1", port, timeout=1)
    assert result["up"] is False
    assert result["error"]
