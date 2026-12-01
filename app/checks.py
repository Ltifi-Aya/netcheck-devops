"""Vérifications de disponibilité réseau, étape par étape."""
import http.client
import socket
import ssl
import time

# Protocole déduit du port quand rien n'est précisé
SCHEMES = {80: "http", 8000: "http", 8080: "http", 443: "https", 8443: "https"}
CERT_WARNING_DAYS = 30


def parse_targets(raw):
    """Transforme "nom=hôte:port,nom2=hôte2:port2" en liste de dictionnaires."""
    targets = []
    for item in filter(None, (p.strip() for p in raw.split(","))):
        name, _, address = item.partition("=")
        host, _, port = address.rpartition(":")
        if not name or not host or not port.isdigit():
            raise ValueError(f"Cible invalide : {item!r} (format attendu nom=hôte:port)")
        port = int(port)
        if not 0 < port < 65536:
            raise ValueError(f"Port hors limites : {port}")
        targets.append({"name": name, "host": host, "port": port})
    return targets


def _ms(start):
    return round((time.perf_counter() - start) * 1000, 2)


def dns_step(host, port):
    """Étape 1 : traduire le nom en adresse IP (résolution DNS)."""
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        return {"step": "dns", "ok": False, "ms": None, "ip": None,
                "detail": f"nom introuvable ({exc.strerror})"}
    ip = infos[0][4][0]
    return {"step": "dns", "ok": True, "ms": _ms(start), "ip": ip, "detail": ip}


def tcp_step(ip, port, timeout=2.0):
    """Étape 2 : ouvrir une connexion TCP vers l'adresse obtenue."""
    start = time.perf_counter()
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return {"step": "tcp", "ok": True, "ms": _ms(start), "detail": f"port {port} ouvert"}
    except ConnectionRefusedError:
        detail = f"port {port} fermé, rien n'écoute (connexion refusée)"
    except socket.timeout:
        detail = f"aucune réponse en {timeout:g} s (pare-feu ou machine éteinte)"
    except OSError as exc:
        detail = f"connexion impossible ({exc.strerror or exc})"
    return {"step": "tcp", "ok": False, "ms": None, "detail": detail}


def days_until(not_after, now=None):
    """Nombre de jours avant la date d'expiration d'un certificat (format renvoyé par ssl)."""
    now = time.time() if now is None else now
    return int((ssl.cert_time_to_seconds(not_after) - now) // 86400)


def tls_step(host, ip, port, timeout=2.0):
    """Étape 3 : négocier TLS et vérifier le certificat (validité, nom, expiration)."""
    start = time.perf_counter()
    context = ssl.create_default_context()
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=host) as tls:
                cert = tls.getpeercert()
    except ssl.SSLCertVerificationError as exc:
        return {"step": "tls", "ok": False, "ms": None, "days_left": None,
                "detail": f"certificat refusé ({exc.verify_message})"}
    except (ssl.SSLError, OSError) as exc:
        return {"step": "tls", "ok": False, "ms": None, "days_left": None,
                "detail": f"négociation TLS impossible ({getattr(exc, 'reason', None) or exc})"}
    days = days_until(cert["notAfter"])
    detail = f"certificat valide, expire dans {days} jours"
    if days < CERT_WARNING_DAYS:
        detail += " (à renouveler)"
    return {"step": "tls", "ok": True, "ms": _ms(start), "days_left": days, "detail": detail}


def http_step(host, port, scheme, timeout=2.0):
    """Étape 4 : envoyer une vraie requête HTTP et lire le code de réponse."""
    start = time.perf_counter()
    if scheme == "https":
        conn = http.client.HTTPSConnection(host, port, timeout=timeout, context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    try:
        conn.request("GET", "/", headers={"User-Agent": "NetCheck"})
        resp = conn.getresponse()
        status, reason = resp.status, resp.reason
    except (OSError, http.client.HTTPException) as exc:
        return {"step": "http", "ok": False, "ms": None, "status": None,
                "detail": f"pas de réponse HTTP valide ({exc})"}
    finally:
        conn.close()
    if status >= 500:
        return {"step": "http", "ok": False, "ms": None, "status": status,
                "detail": f"le serveur répond mais est en erreur (HTTP {status} {reason})"}
    return {"step": "http", "ok": True, "ms": _ms(start), "status": status, "detail": f"HTTP {status} {reason}"}


def diagnose(host, port, timeout=2.0, scheme=None):
    """Enchaîne DNS, TCP, puis TLS et HTTP si le service est web. S'arrête à la première étape en échec."""
    scheme = scheme or SCHEMES.get(port)
    steps = [dns_step(host, port)]
    if steps[-1]["ok"]:
        steps.append(tcp_step(steps[0]["ip"], port, timeout))
    if steps[-1]["ok"] and scheme == "https":
        steps.append(tls_step(host, steps[0]["ip"], port, timeout))
    if steps[-1]["ok"] and scheme in ("http", "https"):
        steps.append(http_step(host, port, scheme, timeout))
    failed = next((s for s in steps if not s["ok"]), None)
    tcp = next((s for s in steps if s["step"] == "tcp"), None)
    tls = next((s for s in steps if s["step"] == "tls"), None)
    return {
        "host": host,
        "port": port,
        "up": failed is None,
        "latency_ms": tcp["ms"] if tcp and not failed else None,
        "error": f"{failed['step'].upper()} : {failed['detail']}" if failed else None,
        "failed_step": failed["step"] if failed else None,
        "cert_days_left": tls["days_left"] if tls else None,
        "steps": steps,
    }


def tcp_check(host, port, timeout=2.0):
    """Ancien nom, gardé pour que le reste du code continue de fonctionner."""
    return diagnose(host, port, timeout)