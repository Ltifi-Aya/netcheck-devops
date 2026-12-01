import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.checks import days_until, diagnose


def make_server(status):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def web_ok():
    server = make_server(200)
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture
def web_broken():
    server = make_server(500)
    yield server.server_address[1]
    server.shutdown()


def test_http_tout_va_bien(web_ok):
    result = diagnose("127.0.0.1", web_ok, timeout=1, scheme="http")
    assert result["up"] is True
    assert [s["step"] for s in result["steps"]] == ["dns", "tcp", "http"]
    assert result["steps"][-1]["status"] == 200


def test_http_erreur_serveur(web_broken):
    result = diagnose("127.0.0.1", web_broken, timeout=1, scheme="http")
    assert result["up"] is False
    assert result["failed_step"] == "http"
    assert "500" in result["error"]


def test_tls_sur_un_serveur_sans_tls(web_ok):
    # le serveur parle HTTP en clair : la négociation TLS doit échouer
    result = diagnose("127.0.0.1", web_ok, timeout=1, scheme="https")
    assert result["failed_step"] == "tls"


def test_jours_avant_expiration():
    now = 1_893_456_000  # 1er janvier 2030 à minuit (UTC)
    assert days_until("Jan 31 00:00:00 2030 GMT", now) == 30
    assert days_until("Dec 31 00:00:00 2029 GMT", now) == -1